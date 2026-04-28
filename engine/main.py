"""
Asymmetric RPG Engine — FastAPI application.
M2: adds campaign authoring routes on top of M1 session infrastructure.
"""
from __future__ import annotations
import socket
import uuid
import io
import base64
import json
import time
import random
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from engine.session import SessionManager, GameSession
from engine.speech import LocalSpeechService, SpeechChunk
from engine.schemas.character import CharacterSheet, CharacterTraits, SenseProfile
from engine.campaign import (
    Campaign, list_campaigns, load_campaign, save_campaign,
    delete_campaign, save_asset, validate_campaign, slugify, is_valid_slug,
)


# ---------------------------------------------------------------------------
# App + singleton session manager
# ---------------------------------------------------------------------------

app = FastAPI(title="Asymmetric RPG Engine", version="0.2.0-M2")
app.mount("/static", StaticFiles(directory="static"), name="static")

sessions = SessionManager()
speech_service = LocalSpeechService()


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def make_qr_data_url(url: str) -> str:
    try:
        import qrcode
        qr = qrcode.QRCode(box_size=6, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode()
        return f"data:image/png;base64,{b64}"
    except ImportError:
        return ""


def _png_data_url_from_bytes(png_bytes: bytes) -> str:
    b64 = base64.b64encode(png_bytes).decode()
    return f"data:image/png;base64,{b64}"


def _audio_chunk_to_speech_chunk(
    session_id: str,
    data: dict,
    *,
    source_type: str,
    source_id: str,
) -> SpeechChunk:
    b64 = str(data.get("pcm16_b64") or "")
    try:
        pcm16 = base64.b64decode(b64.encode("utf-8"))
    except Exception as exc:
        raise HTTPException(400, "Invalid audio chunk payload.") from exc
    sample_rate = int(data.get("sample_rate") or 16000)
    ts_start_ms = int(data.get("ts_start") or int(time.time() * 1000))
    ts_end_ms = int(data.get("ts_end") or ts_start_ms)
    if ts_end_ms <= ts_start_ms:
        ts_end_ms = ts_start_ms + 1000
    return SpeechChunk(
        session_id=session_id,
        source_type=source_type,
        source_id=source_id,
        pcm16=pcm16,
        sample_rate=sample_rate,
        ts_start_ms=ts_start_ms,
        ts_end_ms=ts_end_ms,
    )


async def _ingest_speech_chunk(session: GameSession, chunk: SpeechChunk) -> Optional[dict]:
    source_key = f"{chunk.source_type}:{chunk.source_id}"
    buf = session.speech_buffers.get(source_key)
    active, _rms = speech_service.should_process(chunk)

    # On silence/noise chunk, flush pending utterance if exists.
    if not active:
        if buf and buf.get("pcm_parts"):
            return await _flush_speech_buffer(session, source_key)
        return None

    if not buf:
        buf = {
            "source_type": chunk.source_type,
            "source_id": chunk.source_id,
            "sample_rate": chunk.sample_rate,
            "ts_start": chunk.ts_start_ms,
            "ts_end": chunk.ts_end_ms,
            "pcm_parts": [],
        }
        session.speech_buffers[source_key] = buf

    buf["pcm_parts"].append(chunk.pcm16)
    buf["ts_end"] = chunk.ts_end_ms
    # Flush every ~3.2s to keep latency acceptable.
    if int(buf["ts_end"]) - int(buf["ts_start"]) >= 3200:
        return await _flush_speech_buffer(session, source_key)
    return None


async def _flush_speech_buffer(session: GameSession, source_key: str) -> Optional[dict]:
    buf = session.speech_buffers.get(source_key)
    if not buf or not buf.get("pcm_parts"):
        return None
    total_len = sum(len(p) for p in buf["pcm_parts"])
    if total_len <= 0:
        session.speech_buffers[source_key] = {
            **buf,
            "pcm_parts": [],
            "ts_start": buf.get("ts_end", int(time.time() * 1000)),
        }
        return None
    pcm = b"".join(buf["pcm_parts"])
    result = speech_service.process_chunk(
        SpeechChunk(
            session_id=session.session_id,
            source_type=buf["source_type"],
            source_id=buf["source_id"],
            pcm16=pcm,
            sample_rate=int(buf.get("sample_rate", 16000)),
            ts_start_ms=int(buf.get("ts_start", int(time.time() * 1000))),
            ts_end_ms=int(buf.get("ts_end", int(time.time() * 1000))),
        )
    )
    # Reset rolling utterance buffer.
    session.speech_buffers[source_key] = {
        **buf,
        "pcm_parts": [],
        "ts_start": int(buf.get("ts_end", int(time.time() * 1000))),
    }
    if not result:
        return None
    entry = session.add_speech_entry(
        source_type=result["source_type"],
        source_id=result["source_id"],
        ts_start_ms=result["ts_start"],
        ts_end_ms=result["ts_end"],
        raw_text=result["raw_text"],
        clean_text=result["clean_text"],
        confidence=float(result["confidence"]),
        status=result.get("status", "final"),
    )
    await session.notify_dm({
        "type": "speech_update",
        "entries": [entry],
        "speech_seq": session.speech_seq,
    })
    return entry


def generate_visual_crypto_shares(message: str, width: int = 280, height: int = 120) -> tuple[str, str]:
    """
    Generate simple 2-of-2 visual cryptography shares as PNG data URLs.
    Shares use 2x2 expansion blocks; overlay reveals the message.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for stacked transparency generation.") from exc

    # Build monochrome target image with text centered.
    target = Image.new("1", (width, height), 1)  # white background
    draw = ImageDraw.Draw(target)
    text = (message or "SECRET").strip()[:80]
    bbox = draw.textbbox((0, 0), text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text(((width - tw) // 2, (height - th) // 2), text, fill=0)

    expanded_w = width * 2
    expanded_h = height * 2
    share1 = Image.new("1", (expanded_w, expanded_h), 1)
    share2 = Image.new("1", (expanded_w, expanded_h), 1)
    s1 = share1.load()
    s2 = share2.load()
    src = target.load()

    pattern_a = [(0, 0), (1, 1)]  # diagonal
    pattern_b = [(1, 0), (0, 1)]  # anti-diagonal

    for y in range(height):
        for x in range(width):
            white = src[x, y] == 1
            choose_a = random.randint(0, 1) == 0
            p1 = pattern_a if choose_a else pattern_b
            p2 = p1 if white else (pattern_b if choose_a else pattern_a)
            ox = x * 2
            oy = y * 2

            # Fill 2x2 white first.
            s1[ox, oy] = 1
            s1[ox + 1, oy] = 1
            s1[ox, oy + 1] = 1
            s1[ox + 1, oy + 1] = 1
            s2[ox, oy] = 1
            s2[ox + 1, oy] = 1
            s2[ox, oy + 1] = 1
            s2[ox + 1, oy + 1] = 1

            for dx, dy in p1:
                s1[ox + dx, oy + dy] = 0
            for dx, dy in p2:
                s2[ox + dx, oy + dy] = 0

    # Add basic corner markers for alignment cues.
    m = 12
    d1 = ImageDraw.Draw(share1)
    d2 = ImageDraw.Draw(share2)
    for d in (d1, d2):
        d.rectangle((2, 2, m, m), outline=0, width=2)
        d.rectangle((expanded_w - m - 2, 2, expanded_w - 2, m), outline=0, width=2)
        d.rectangle((2, expanded_h - m - 2, m, expanded_h - 2), outline=0, width=2)
        d.rectangle((expanded_w - m - 2, expanded_h - m - 2, expanded_w - 2, expanded_h - 2), outline=0, width=2)

    b1 = io.BytesIO()
    b2 = io.BytesIO()
    share1.save(b1, format="PNG")
    share2.save(b2, format="PNG")
    return _png_data_url_from_bytes(b1.getvalue()), _png_data_url_from_bytes(b2.getvalue())


def generate_noise_data_url(width: int = 320, height: int = 320, block: int = 8) -> str:
    """Create a grayscale noise tile image for pulse-frame decoy use."""
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for pulse frame generation.") from exc

    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    for y in range(0, height, block):
        for x in range(0, width, block):
            v = random.randint(80, 220)
            draw.rectangle((x, y, min(x + block - 1, width - 1), min(y + block - 1, height - 1)), fill=v)
    b = io.BytesIO()
    img.save(b, format="PNG")
    return _png_data_url_from_bytes(b.getvalue())


def generate_temporal_split_frames(
    message: str,
    frame_count: int = 3,
    width: int = 320,
    height: int = 180,
) -> list[str]:
    """
    Generate N temporal frames whose XOR recomposition reveals hidden text.
    Each frame appears as innocuous grayscale noise.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for temporal split generation.") from exc

    frame_count = max(2, min(4, frame_count))

    # Build binary target mask (white text on black).
    target_img = Image.new("1", (width, height), 0)
    draw = ImageDraw.Draw(target_img)
    text = (message or "SECRET").strip()[:120]
    bbox = draw.textbbox((0, 0), text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text(((width - tw) // 2, (height - th) // 2), text, fill=1)
    target = target_img.load()

    total = width * height
    planes: list[bytearray] = [bytearray(total) for _ in range(frame_count)]

    # First N-1 random planes.
    for i in range(frame_count - 1):
        p = planes[i]
        for idx in range(total):
            p[idx] = random.randint(0, 1)

    # Last plane chosen so XOR(all planes) == target bit.
    last = planes[frame_count - 1]
    idx = 0
    for y in range(height):
        for x in range(width):
            bit = 1 if target[x, y] else 0
            for i in range(frame_count - 1):
                bit ^= planes[i][idx]
            last[idx] = bit
            idx += 1

    # Render each bit-plane as natural-looking grayscale texture.
    out: list[str] = []
    for i in range(frame_count):
        img = Image.new("L", (width, height), 128)
        px = img.load()
        p = planes[i]
        idx = 0
        for y in range(height):
            for x in range(width):
                # Encode bit subtly into brightness band.
                bit = p[idx]
                base = random.randint(90, 210)
                if bit:
                    base = min(255, base + 24)
                else:
                    base = max(0, base - 24)
                px[x, y] = base
                idx += 1
        b = io.BytesIO()
        img.save(b, format="PNG")
        out.append(_png_data_url_from_bytes(b.getvalue()))
    return out


def generate_dual_key_artifact(
    payload_by_key: dict[str, str],
    width: int = 420,
    height: int = 240,
) -> dict:
    """
    Build one shared artifact image plus per-key hidden payload maps.
    Artifact is identical for all players; decoder key selects which map to reveal.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for dual-key artifact generation.") from exc

    # Shared decorative artifact.
    artifact = Image.new("RGB", (width, height), (28, 24, 18))
    d = ImageDraw.Draw(artifact)
    for y in range(height):
        v = int(40 + (y / max(1, height - 1)) * 50)
        d.line((0, y, width, y), fill=(v, v - 8, v - 14))
    for _ in range(700):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)
        a = random.randint(60, 150)
        d.point((x, y), fill=(a, a - 8, a - 12))

    # Light ornamental borders.
    d.rectangle((6, 6, width - 7, height - 7), outline=(170, 140, 90), width=1)
    d.rectangle((14, 14, width - 15, height - 15), outline=(120, 95, 60), width=1)

    art_buf = io.BytesIO()
    artifact.save(art_buf, format="PNG")
    artifact_url = _png_data_url_from_bytes(art_buf.getvalue())

    reveals: dict[str, str] = {}
    for key_name, payload in payload_by_key.items():
        mask = Image.new("L", (width, height), 0)
        md = ImageDraw.Draw(mask)
        clean = (payload or "").strip()[:100] or f"{key_name.upper()} MESSAGE"
        bbox = md.textbbox((0, 0), clean)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        md.text(((width - tw) // 2, (height - th) // 2), clean, fill=255)
        mb = io.BytesIO()
        mask.save(mb, format="PNG")
        reveals[key_name] = _png_data_url_from_bytes(mb.getvalue())

    return {
        "artifact": artifact_url,
        "reveals": reveals,
        "width": width,
        "height": height,
    }


def generate_moire_pair(
    message: str,
    width: int = 420,
    height: int = 260,
    stripe_step: int = 6,
) -> dict[str, str | int]:
    """
    Generate a moire pair:
    - base image: striped background with hidden-message-driven offsets
    - overlay image: transparent-like vertical mask represented as PNG
    Overlaying them with alignment reveals the hidden text contrast.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for moire pair generation.") from exc

    stripe_step = max(3, min(14, stripe_step))

    # Hidden text mask.
    mask = Image.new("1", (width, height), 0)
    md = ImageDraw.Draw(mask)
    text = (message or "HIDDEN").strip()[:100]
    bbox = md.textbbox((0, 0), text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    md.text(((width - tw) // 2, (height - th) // 2), text, fill=1)
    mpx = mask.load()

    # Base image with message-dependent stripe phase.
    base = Image.new("L", (width, height), 235)
    bd = ImageDraw.Draw(base)
    for x in range(0, width, stripe_step):
        bd.line((x, 0, x, height), fill=90, width=1)

    # Add phase-shifted lines over hidden text regions.
    for y in range(height):
        for x in range(width):
            if mpx[x, y]:
                if ((x + stripe_step // 2) % stripe_step) == 0:
                    base.putpixel((x, y), 40)

    # Overlay mask pattern (black bars + transparent intervals simulated on white).
    overlay = Image.new("L", (width, height), 255)
    od = ImageDraw.Draw(overlay)
    for x in range(0, width, stripe_step):
        od.line((x, 0, x, height), fill=0, width=1)

    b1 = io.BytesIO()
    b2 = io.BytesIO()
    base.save(b1, format="PNG")
    overlay.save(b2, format="PNG")
    return {
        "base": _png_data_url_from_bytes(b1.getvalue()),
        "overlay": _png_data_url_from_bytes(b2.getvalue()),
        "width": width,
        "height": height,
        "stripe_step": stripe_step,
    }


def generate_parallax_pair(
    message: str,
    width: int = 420,
    height: int = 240,
    shift: int = 8,
) -> dict[str, str | int]:
    """
    Generate two near-identical images with hidden message encoded as local x-shift disparity.
    Decipher compares the pair and reconstructs disparity mask.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for parallax pair generation.") from exc

    shift = max(2, min(20, shift))

    # Base texture.
    base = Image.new("L", (width, height), 138)
    bd = ImageDraw.Draw(base)
    for y in range(height):
        band = int(118 + (y / max(1, height - 1)) * 42)
        bd.line((0, y, width, y), fill=band, width=1)
    for _ in range(1500):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)
        v = random.randint(70, 205)
        base.putpixel((x, y), v)

    # Hidden message mask.
    mask = Image.new("1", (width, height), 0)
    md = ImageDraw.Draw(mask)
    text = (message or "HIDDEN").strip()[:100]
    bbox = md.textbbox((0, 0), text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    md.text(((width - tw) // 2, (height - th) // 2), text, fill=1)
    mpx = mask.load()

    left = base.copy()
    right = Image.new("L", (width, height), 140)
    lpx = left.load()
    rpx = right.load()

    # Default: right ~= left, hidden regions shifted by +shift x.
    for y in range(height):
        for x in range(width):
            sx = x
            if mpx[x, y]:
                sx = min(width - 1, x + shift)
            rpx[x, y] = lpx[sx, y]

    b1 = io.BytesIO()
    b2 = io.BytesIO()
    left.save(b1, format="PNG")
    right.save(b2, format="PNG")
    return {
        "left": _png_data_url_from_bytes(b1.getvalue()),
        "right": _png_data_url_from_bytes(b2.getvalue()),
        "width": width,
        "height": height,
        "shift": shift,
    }


def generate_angle_dependent_sample(
    message: str,
    width: int = 480,
    height: int = 280,
) -> dict[str, str | int]:
    """
    Generate a sample warped image plus reference target for angle-dependent decode trials.
    The warped image mimics a perspective-skewed capture.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise HTTPException(500, "Pillow is required for angle-dependent sample generation.") from exc

    # Canonical target with payload text.
    target = Image.new("L", (width, height), 18)
    td = ImageDraw.Draw(target)
    for y in range(height):
        v = int(22 + (y / max(1, height - 1)) * 45)
        td.line((0, y, width, y), fill=v, width=1)
    td.rectangle((8, 8, width - 9, height - 9), outline=120, width=1)
    text = (message or "ALIGN THE IMAGE").strip()[:100]
    bbox = td.textbbox((0, 0), text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    td.text(((width - tw) // 2, (height - th) // 2), text, fill=245)

    # Simulate perspective/tilt capture by affine transform.
    warped = target.transform(
        (width, height),
        Image.AFFINE,
        (
            1.0, 0.28, -42,   # x' = x + 0.28y - 42
            0.10, 1.0, -14,   # y' = 0.10x + y - 14
        ),
        resample=Image.BILINEAR,
        fillcolor=10,
    )

    # Add mild noise to warped image.
    wp = warped.load()
    for _ in range((width * height) // 18):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)
        wp[x, y] = max(0, min(255, wp[x, y] + random.randint(-18, 18)))

    b_target = io.BytesIO()
    b_warp = io.BytesIO()
    target.save(b_target, format="PNG")
    warped.save(b_warp, format="PNG")
    return {
        "target_image": _png_data_url_from_bytes(b_target.getvalue()),
        "warped_image": _png_data_url_from_bytes(b_warp.getvalue()),
        "width": width,
        "height": height,
    }


# ---------------------------------------------------------------------------
# HTTP routes — pages
# ---------------------------------------------------------------------------

@app.get("/", response_class=RedirectResponse)
async def root_redirect():
    """Redirect root to the DM hub — hub is now the entry point."""
    return RedirectResponse(url="/hub", status_code=302)


@app.get("/hub", response_class=HTMLResponse)
async def dm_hub():
    with open("static/hub.html", encoding="utf-8") as f:
        return f.read()


@app.get("/session", response_class=HTMLResponse)
async def session_start():
    """Session start page — formerly at /. Accepts ?campaign=slug to pre-select."""
    with open("static/session.html", encoding="utf-8") as f:
        return f.read()


@app.get("/author", response_class=HTMLResponse)
async def campaign_author():
    with open("static/author.html", encoding="utf-8") as f:
        return f.read()


@app.get("/dm/{session_id}", response_class=HTMLResponse)
async def dm_console(session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    with open("static/dm.html", encoding="utf-8") as f:
        return f.read()


@app.get("/join/{session_id}", response_class=HTMLResponse)
async def player_join(session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found — ask your DM for the QR code.")
    with open("static/join.html", encoding="utf-8") as f:
        return f.read()


@app.get("/play/{session_id}", response_class=HTMLResponse)
async def player_view(session_id: str):
    with open("static/player.html", encoding="utf-8") as f:
        return f.read()


@app.get("/player-voice-test/{session_id}", response_class=HTMLResponse)
async def player_voice_test(session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    with open("static/player_voice_test.html", encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# HTTP routes — campaign CRUD
# ---------------------------------------------------------------------------

class NewCampaignRequest(BaseModel):
    name: str
    slug: str = ""          # auto-derived from name if blank
    description: str = ""


@app.get("/api/campaigns")
async def api_list_campaigns():
    return {"campaigns": list_campaigns()}


@app.post("/api/campaigns", status_code=201)
async def api_create_campaign(req: NewCampaignRequest):
    slug = req.slug.strip() or slugify(req.name)
    if not is_valid_slug(slug):
        raise HTTPException(400, f"Slug '{slug}' is not filesystem-safe (lowercase letters, digits, underscores only).")
    import os
    if os.path.isfile(f"campaigns/{slug}/campaign.json"):
        raise HTTPException(409, f"Campaign '{slug}' already exists.")
    campaign = Campaign(name=req.name, slug=slug, description=req.description)
    save_campaign(campaign)
    return {"slug": slug, "name": campaign.name}


@app.get("/api/campaigns/{slug}")
async def api_get_campaign(slug: str):
    try:
        campaign = load_campaign(slug)
    except FileNotFoundError:
        raise HTTPException(404, f"Campaign '{slug}' not found.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return campaign.model_dump()


@app.put("/api/campaigns/{slug}")
async def api_save_campaign(slug: str, body: Campaign):
    if body.slug != slug:
        raise HTTPException(400, "Slug in URL and body must match.")
    try:
        save_campaign(body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"status": "saved"}


@app.delete("/api/campaigns/{slug}", status_code=204)
async def api_delete_campaign(slug: str):
    try:
        delete_campaign(slug)
    except FileNotFoundError:
        raise HTTPException(404, f"Campaign '{slug}' not found.")


@app.post("/api/campaigns/{slug}/validate")
async def api_validate_campaign(slug: str):
    try:
        campaign = load_campaign(slug)
    except FileNotFoundError:
        raise HTTPException(404, f"Campaign '{slug}' not found.")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    warnings = validate_campaign(campaign)
    return {"warnings": [w.model_dump() for w in warnings]}


@app.get("/api/tools/random-dnd5e-party")
async def api_random_dnd5e_party(count: int = Query(4, ge=1, le=12)):
    """
    Authoring / preview helper: monoclass level-1-style random characters (D&D 5e).
    Does not require a campaign slug. Multiclass is never generated.
    """
    from engine.character_random import random_dnd5e_preset

    party_out: list[dict] = []
    for _ in range(count):
        p = random_dnd5e_preset()
        party_out.append({
            "name": p.character_name,
            "skills": dict(p.traits.skills),
            "proficiencies": list(p.traits.proficiencies),
            "languages": list(p.traits.languages),
            "attributes": dict(p.traits.attributes),
            "darkvision": p.traits.senses.darkvision,
            "dnd5e": p.dnd5e.model_dump() if p.dnd5e else None,
        })
    return {
        "party": party_out,
        "note": "Monoclass only; multiclass not supported by the random generator.",
    }


@app.get("/api/tools/pulse-qr/frames")
async def api_pulse_qr_frames(
    payload: str = Query(..., min_length=1, max_length=280),
    size: int = Query(320, ge=160, le=640),
    fps: int = Query(10, ge=2, le=24),
):
    """
    Returns two frames:
    - frame_a: decoy grayscale noise
    - frame_b: QR frame encoding the payload
    Used by pulse QR trial and future creator UI.
    """
    frame_a = generate_noise_data_url(width=size, height=size, block=max(4, size // 48))
    frame_b = make_qr_data_url(payload)
    if not frame_b:
        raise HTTPException(500, "qrcode package unavailable on server.")
    return {
        "frame_a": frame_a,
        "frame_b": frame_b,
        "fps": fps,
        "size": size,
        "note": "Alternate A/B frames at provided fps for pulse effect.",
    }


@app.get("/api/tools/temporal-split/frames")
async def api_temporal_split_frames(
    payload: str = Query(..., min_length=1, max_length=120),
    frame_count: int = Query(3, ge=2, le=4),
    width: int = Query(320, ge=200, le=720),
    height: int = Query(180, ge=120, le=480),
):
    """
    Generate temporal split frames where XOR recomposition yields hidden payload text mask.
    """
    frames = generate_temporal_split_frames(
        message=payload,
        frame_count=frame_count,
        width=width,
        height=height,
    )
    return {
        "frames": frames,
        "frame_count": frame_count,
        "width": width,
        "height": height,
        "recompose_mode": "xor_luma_threshold",
    }


@app.get("/api/tools/dual-key/artifact")
async def api_dual_key_artifact(
    key_a: str = Query("class:wizard"),
    payload_a: str = Query("Arcane vault opens at first moon.", min_length=1, max_length=100),
    key_b: str = Query("faction:veil"),
    payload_b: str = Query("The veil sentinel is a false ally.", min_length=1, max_length=100),
    width: int = Query(420, ge=260, le=800),
    height: int = Query(240, ge=140, le=500),
):
    """
    One shared artifact + two key-conditioned reveal outputs.
    Decoder chooses reveal layer by profile key.
    """
    built = generate_dual_key_artifact(
        payload_by_key={
            key_a: payload_a,
            key_b: payload_b,
        },
        width=width,
        height=height,
    )
    return {
        "artifact": built["artifact"],
        "reveals": built["reveals"],
        "keys": [key_a, key_b],
        "width": built["width"],
        "height": built["height"],
        "mode": "key_conditioned_reveal",
    }


@app.get("/api/tools/moire-pair/generate")
async def api_moire_pair_generate(
    payload: str = Query(..., min_length=1, max_length=100),
    width: int = Query(420, ge=240, le=900),
    height: int = Query(260, ge=140, le=560),
    stripe_step: int = Query(6, ge=3, le=14),
):
    built = generate_moire_pair(
        message=payload,
        width=width,
        height=height,
        stripe_step=stripe_step,
    )
    return {
        "base_image": built["base"],
        "overlay_image": built["overlay"],
        "width": built["width"],
        "height": built["height"],
        "stripe_step": built["stripe_step"],
        "mode": "moire_overlay_align",
    }


@app.get("/api/tools/parallax-pair/generate")
async def api_parallax_pair_generate(
    payload: str = Query(..., min_length=1, max_length=100),
    width: int = Query(420, ge=240, le=900),
    height: int = Query(240, ge=140, le=560),
    shift: int = Query(8, ge=2, le=20),
):
    built = generate_parallax_pair(
        message=payload,
        width=width,
        height=height,
        shift=shift,
    )
    return {
        "left_image": built["left"],
        "right_image": built["right"],
        "width": built["width"],
        "height": built["height"],
        "shift": built["shift"],
        "mode": "pair_disparity_decode",
    }


@app.get("/api/tools/angle-dependent/sample")
async def api_angle_dependent_sample(
    payload: str = Query(..., min_length=1, max_length=100),
    width: int = Query(480, ge=260, le=900),
    height: int = Query(280, ge=160, le=600),
):
    built = generate_angle_dependent_sample(
        message=payload,
        width=width,
        height=height,
    )
    return {
        "warped_image": built["warped_image"],
        "target_image": built["target_image"],
        "width": built["width"],
        "height": built["height"],
        "mode": "perspective_correction_decode",
    }


@app.post("/api/campaigns/{slug}/assets")
async def api_upload_asset(slug: str, file: UploadFile = File(...)):
    import os
    if not os.path.isdir(f"campaigns/{slug}"):
        raise HTTPException(404, f"Campaign '{slug}' not found.")
    data = await file.read()
    path = save_asset(slug, file.filename or "upload", data)
    filename = os.path.basename(path)
    return {"path": path, "url": f"/api/campaigns/{slug}/assets/{filename}"}


@app.get("/api/campaigns/{slug}/assets/{filename}")
async def api_get_asset(slug: str, filename: str):
    import os
    assets_dir = os.path.abspath(os.path.join("campaigns", slug, "assets"))
    full_path = os.path.abspath(os.path.join(assets_dir, filename))
    if not full_path.startswith(assets_dir + os.sep):
        raise HTTPException(400, "Invalid asset path.")
    if not os.path.isfile(full_path):
        raise HTTPException(404, "Asset not found.")
    return FileResponse(full_path)


# ---------------------------------------------------------------------------
# HTTP routes — session presets (join page uses this)
# ---------------------------------------------------------------------------

@app.get("/api/session/{session_id}/presets")
async def api_session_presets(session_id: str):
    """
    Returns name + icon only for each preset character in the loaded campaign.
    Full stats are never sent at this stage — only transmitted on character submit.
    """
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if not session.campaign:
        return {"presets": []}
    return {
        "presets": [
            {"preset_id": p.preset_id, "character_name": p.character_name,
             "icon": p.icon, "color": p.color}
            for p in session.campaign.preset_characters
        ]
    }


@app.get("/api/session/{session_id}/preset/{preset_id}")
async def api_get_preset(session_id: str, preset_id: str):
    """
    Returns full stats for one preset so join.html can pre-fill the form.
    Called only after the player explicitly selects a preset.
    """
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if not session.campaign:
        raise HTTPException(404, "No campaign loaded for this session")
    match = next((p for p in session.campaign.preset_characters if p.preset_id == preset_id), None)
    if not match:
        raise HTTPException(404, f"Preset '{preset_id}' not found")
    return match.model_dump()


# ---------------------------------------------------------------------------
# HTTP routes — existing session API (unchanged from M1)
# ---------------------------------------------------------------------------

class StartSessionRequest(BaseModel):
    session_name: str
    campaign_slug: str = ""     # optional: load a saved campaign on session start


@app.post("/api/session/start")
async def start_session(req: StartSessionRequest):
    session = sessions.create_session(req.session_name)
    if req.campaign_slug:
        try:
            session.campaign = load_campaign(req.campaign_slug)
            session._log(f"Campaign loaded: {session.campaign.name}")
        except (FileNotFoundError, ValueError) as exc:
            session._log(f"Warning: could not load campaign '{req.campaign_slug}': {exc}")

    local_ip = get_local_ip()
    join_url = f"http://{local_ip}:8000/join/{session.session_id}"
    qr_data = make_qr_data_url(join_url)
    return {
        "session_id": session.session_id,
        "session_name": session.session_name,
        "campaign": session.campaign.name if session.campaign else None,
        "join_url": join_url,
        "qr_data_url": qr_data,
        "local_ip": local_ip,
    }


@app.get("/api/session/{session_id}/players")
async def get_players(session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    return {"players": session.player_list_summary()}


@app.get("/api/session/{session_id}/log")
async def get_log(session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    return {"log": session.log}


@app.get("/api/session/{session_id}/speech")
async def get_speech_log(
    session_id: str,
    after_id: int = Query(0, ge=0),
    player_id: str = Query("", description="Optional player_id to return only that player's speech."),
):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    entries = session.speech_log_since(after_id)
    pid = player_id.strip()
    if pid:
        entries = [
            e for e in entries
            if e.get("source_type") == "player" and e.get("source_id") == pid
        ]
    return {"entries": entries, "speech_seq": session.speech_seq}


@app.get("/api/session/{session_id}/speech/test-summary")
async def get_speech_test_summary(session_id: str):
    """
    DM-side testing helper:
    - total entry counts
    - count grouped by speaker
    - latest transcript rows
    """
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    by_speaker: dict[str, int] = {}
    for e in session.speech_log:
        speaker = str(e.get("display_name") or e.get("source_id") or "Unknown")
        by_speaker[speaker] = by_speaker.get(speaker, 0) + 1
    return {
        "session_id": session.session_id,
        "session_name": session.session_name,
        "speech_seq": session.speech_seq,
        "total_entries": len(session.speech_log),
        "by_speaker": by_speaker,
        "latest_entries": session.speech_log[-20:],
    }


@app.post("/api/session/{session_id}/speech/test-clear")
async def clear_speech_test_log(session_id: str):
    """
    DM-side testing helper to clear in-memory speech logs between test runs.
    """
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    session.speech_log = []
    session.speech_seq = 0
    session.speech_buffers = {}
    session._log("Speech test log cleared.")
    await session.notify_dm({
        "type": "speech_update",
        "entries": [],
        "speech_seq": session.speech_seq,
    })
    return {"status": "ok", "message": "Speech logs cleared for test run."}


@app.get("/api/session/{session_id}/transcript")
async def export_transcript(session_id: str, format: str = Query("json")):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    fmt = format.lower().strip()
    entries = session.speech_log
    if fmt == "json":
        return {"session_id": session_id, "session_name": session.session_name, "entries": entries}
    if fmt == "txt":
        lines = [f"Transcript — {session.session_name} ({session_id})", ""]
        for e in entries:
            ts = int(e.get("ts_start", 0))
            hhmmss = time.strftime("%H:%M:%S", time.localtime(ts / 1000)) if ts > 0 else "--:--:--"
            who = e.get("display_name", "Unknown")
            txt = e.get("clean_text") or e.get("raw_text") or ""
            lines.append(f"[{hhmmss}] {who}: {txt}")
        return PlainTextResponse("\n".join(lines))
    raise HTTPException(400, "format must be 'json' or 'txt'")


class CharacterSubmit(BaseModel):
    player_name: str
    character_name: str
    system: str = "5e"
    color: str = "#8b7355"
    icon: str = "⚔️"
    skills: dict[str, int] = Field(default_factory=dict)
    attributes: dict[str, int] = {}
    proficiencies: list[str] = Field(default_factory=list)
    languages: list[str] = []
    darkvision: int = 0


class CreateStackedChallengeRequest(BaseModel):
    from_player_id: str
    to_player_id: str
    message: str = Field(min_length=1, max_length=80)


class CreateStackedTransferTokenRequest(BaseModel):
    player_id: str
    challenge_id: str


class ConsumeStackedTransferRequest(BaseModel):
    token: str
    receiver_player_id: str


@app.post("/api/session/{session_id}/character/{player_id}")
async def submit_character(session_id: str, player_id: str, data: CharacterSubmit):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    sheet = CharacterSheet(
        character_id=uuid.uuid4().hex[:8],
        player_name=data.player_name,
        character_name=data.character_name,
        system=data.system,
        color=data.color,
        icon=data.icon,
        traits=CharacterTraits(
            skills=data.skills,
            attributes=data.attributes,
            proficiencies=data.proficiencies,
            languages=data.languages,
            senses=SenseProfile(darkvision=data.darkvision),
        ),
    )
    session.assign_character(player_id, sheet)

    await session.notify_dm({
        "type": "player_updated",
        "players": session.player_list_summary(),
        "log": session.log[-5:],
    })

    return {"status": "ok", "character_id": sheet.character_id}


@app.post("/api/session/{session_id}/tools/stacked/create")
async def create_stacked_challenge(session_id: str, req: CreateStackedChallengeRequest):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if req.from_player_id == req.to_player_id:
        raise HTTPException(400, "Source and target players must be different.")
    if req.from_player_id not in session.players or req.to_player_id not in session.players:
        raise HTTPException(404, "One or more players not found in this session.")

    share_from, share_to = generate_visual_crypto_shares(req.message)
    challenge_id = uuid.uuid4().hex[:10]
    challenge = {
        "challenge_id": challenge_id,
        "from_player_id": req.from_player_id,
        "to_player_id": req.to_player_id,
        "message_label": req.message[:24],
        "consumed": False,
        "created_at": int(time.time()),
        "shares": {
            req.from_player_id: share_from,
            req.to_player_id: share_to,
        },
    }
    session.stacked_challenges[challenge_id] = challenge
    session._log(
        f"Stacked challenge {challenge_id} assigned: {req.from_player_id[:8]} -> {req.to_player_id[:8]}"
    )

    await session.send_to_player(req.from_player_id, {
        "type": "stacked_share_assigned",
        "challenge_id": challenge_id,
        "role": "holder",
        "counterparty_player_id": req.to_player_id,
        "share_image": share_from,
        "message_label": challenge["message_label"],
    })
    await session.send_to_player(req.to_player_id, {
        "type": "stacked_share_assigned",
        "challenge_id": challenge_id,
        "role": "receiver",
        "counterparty_player_id": req.from_player_id,
        "share_image": share_to,
        "message_label": challenge["message_label"],
    })

    await session.notify_dm({
        "type": "stacked_challenge_created",
        "challenge_id": challenge_id,
        "from_player_id": req.from_player_id,
        "to_player_id": req.to_player_id,
        "log": session.log[-5:],
    })
    return {"status": "ok", "challenge_id": challenge_id}


@app.post("/api/session/{session_id}/tools/stacked/transfer-token")
async def create_stacked_transfer_token(session_id: str, req: CreateStackedTransferTokenRequest):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    challenge = session.stacked_challenges.get(req.challenge_id)
    if not challenge:
        raise HTTPException(404, "Challenge not found.")
    if challenge["consumed"]:
        raise HTTPException(400, "Challenge already consumed.")
    if challenge["from_player_id"] != req.player_id:
        raise HTTPException(403, "Only the holder can generate transfer token.")

    token = uuid.uuid4().hex
    session.stacked_tokens[token] = {
        "challenge_id": req.challenge_id,
        "from_player_id": req.player_id,
        "to_player_id": challenge["to_player_id"],
        "expires_at": int(time.time()) + 90,
        "consumed": False,
    }
    qr_payload = json.dumps({
        "tool": "stacked_transfer",
        "session_id": session_id,
        "token": token,
    })
    return {"token": token, "qr_data_url": make_qr_data_url(qr_payload), "expires_in_sec": 90}


@app.post("/api/session/{session_id}/tools/stacked/consume")
async def consume_stacked_transfer(session_id: str, req: ConsumeStackedTransferRequest):
    session = sessions.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    token_state = session.stacked_tokens.get(req.token)
    if not token_state:
        raise HTTPException(404, "Transfer token not found.")
    if token_state["consumed"]:
        raise HTTPException(400, "Transfer token already consumed.")
    if int(time.time()) > token_state["expires_at"]:
        raise HTTPException(400, "Transfer token expired.")
    if token_state["to_player_id"] != req.receiver_player_id:
        raise HTTPException(403, "This token does not belong to this player.")

    challenge = session.stacked_challenges.get(token_state["challenge_id"])
    if not challenge:
        raise HTTPException(404, "Challenge not found.")
    if challenge["consumed"]:
        raise HTTPException(400, "Challenge already consumed.")

    from_player_id = challenge["from_player_id"]
    to_player_id = challenge["to_player_id"]
    transferred = challenge["shares"].get(from_player_id)
    receiver_own = challenge["shares"].get(to_player_id)
    if not transferred or not receiver_own:
        raise HTTPException(500, "Challenge share data missing.")

    token_state["consumed"] = True
    challenge["consumed"] = True
    challenge["consumed_at"] = int(time.time())
    challenge["shares"][from_player_id] = None
    session._log(
        f"Stacked transfer consumed: {from_player_id[:8]} -> {to_player_id[:8]} ({challenge['challenge_id']})"
    )

    await session.send_to_player(from_player_id, {
        "type": "stacked_share_consumed",
        "challenge_id": challenge["challenge_id"],
        "by_player_id": to_player_id,
    })
    await session.send_to_player(to_player_id, {
        "type": "stacked_reveal_ready",
        "challenge_id": challenge["challenge_id"],
        "received_from_player_id": from_player_id,
        "share_a_image": receiver_own,
        "share_b_image": transferred,
    })
    await session.notify_dm({
        "type": "stacked_transfer_consumed",
        "challenge_id": challenge["challenge_id"],
        "from_player_id": from_player_id,
        "to_player_id": to_player_id,
        "log": session.log[-5:],
    })
    return {"status": "ok", "challenge_id": challenge["challenge_id"]}


# ---------------------------------------------------------------------------
# WebSocket — player (unchanged from M1)
# ---------------------------------------------------------------------------

@app.websocket("/ws/player/{session_id}")
async def ws_player(websocket: WebSocket, session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        await websocket.close(code=4004)
        return

    await websocket.accept()
    player_id = uuid.uuid4().hex[:8]
    conn = session.add_player(player_id, websocket)

    await conn.send({"type": "connected", "player_id": player_id, "session_id": session_id})
    await session.notify_dm({
        "type": "player_joined",
        "player_id": player_id,
        "players": session.player_list_summary(),
        "log": session.log[-5:],
        "speech_seq": session.speech_seq,
    })

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            if msg_type == "ping":
                await conn.send({"type": "pong"})
            elif msg_type == "audio_chunk":
                chunk = _audio_chunk_to_speech_chunk(
                    session_id,
                    data,
                    source_type="player",
                    source_id=player_id,
                )
                entry = await _ingest_speech_chunk(session, chunk)
                # Lightweight ack for backpressure/latency monitoring.
                await conn.send({
                    "type": "audio_ack",
                    "ts_end": chunk.ts_end_ms,
                    "accepted": entry is not None,
                })
    except WebSocketDisconnect:
        await _flush_speech_buffer(session, f"player:{player_id}")
        session.remove_player(player_id)
        await session.notify_dm({
            "type": "player_left",
            "player_id": player_id,
            "players": session.player_list_summary(),
            "log": session.log[-5:],
            "speech_seq": session.speech_seq,
        })


# ---------------------------------------------------------------------------
# WebSocket — DM console (unchanged from M1)
# ---------------------------------------------------------------------------

@app.websocket("/ws/dm/{session_id}")
async def ws_dm(websocket: WebSocket, session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        await websocket.close(code=4004)
        return

    await websocket.accept()
    session.register_dm(websocket)

    await session.dm.send({
        "type": "session_state",
        "session_id": session_id,
        "session_name": session.session_name,
        "players": session.player_list_summary(),
        "log": session.log,
        "speech_log": session.speech_log[-100:],
        "speech_seq": session.speech_seq,
    })

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "ping":
                await session.dm.send({"type": "pong"})
            elif msg_type == "request_state":
                await session.dm.send({
                    "type": "session_state",
                    "session_id": session_id,
                    "session_name": session.session_name,
                    "players": session.player_list_summary(),
                    "log": session.log,
                    "speech_log": session.speech_log[-100:],
                    "speech_seq": session.speech_seq,
                })
            elif msg_type == "request_speech":
                after_id = int(data.get("after_id") or 0)
                await session.dm.send({
                    "type": "speech_update",
                    "entries": session.speech_log_since(after_id),
                    "speech_seq": session.speech_seq,
                })
            elif msg_type == "audio_chunk":
                chunk = _audio_chunk_to_speech_chunk(
                    session_id,
                    data,
                    source_type="dm",
                    source_id="dm",
                )
                entry = await _ingest_speech_chunk(session, chunk)
                await session.dm.send({
                    "type": "audio_ack",
                    "ts_end": chunk.ts_end_ms,
                    "accepted": entry is not None,
                })
    except WebSocketDisconnect:
        await _flush_speech_buffer(session, "dm:dm")
        session._log("DM console disconnected.")
