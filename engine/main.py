"""
Asymmetric RPG Engine — FastAPI application.
M2: adds campaign authoring routes on top of M1 session infrastructure.
"""
from __future__ import annotations
import socket
import uuid
import io
import base64
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from engine.session import SessionManager, GameSession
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


@app.post("/api/campaigns/{slug}/assets")
async def api_upload_asset(slug: str, file: UploadFile = File(...)):
    import os
    if not os.path.isdir(f"campaigns/{slug}"):
        raise HTTPException(404, f"Campaign '{slug}' not found.")
    data = await file.read()
    path = save_asset(slug, file.filename or "upload", data)
    return {"path": path}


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
    })

    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await conn.send({"type": "pong"})
    except WebSocketDisconnect:
        session.remove_player(player_id)
        await session.notify_dm({
            "type": "player_left",
            "player_id": player_id,
            "players": session.player_list_summary(),
            "log": session.log[-5:],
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
                })
    except WebSocketDisconnect:
        session._log("DM console disconnected.")
