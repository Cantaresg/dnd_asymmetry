"""
Asymmetric RPG Engine — FastAPI application.
M1: session infrastructure only. No perception logic, no campaign loading.
"""
from __future__ import annotations
import socket
import uuid
import io
import base64
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from engine.session import SessionManager, GameSession
from engine.schemas.character import CharacterSheet, CharacterTraits, SenseProfile


# ---------------------------------------------------------------------------
# App + singleton session manager
# ---------------------------------------------------------------------------

app = FastAPI(title="Asymmetric RPG Engine", version="0.1.0-M1")
app.mount("/static", StaticFiles(directory="static"), name="static")

sessions = SessionManager()


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def get_local_ip() -> str:
    """Auto-detect the outbound LAN IP so QR code works on all player devices."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def make_qr_data_url(url: str) -> str:
    """Return a base64 PNG data URL for the given URL string."""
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

@app.get("/", response_class=HTMLResponse)
async def dm_landing():
    """Serve the DM landing page."""
    with open("static/index.html", encoding="utf-8") as f:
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
# HTTP routes — API
# ---------------------------------------------------------------------------

class StartSessionRequest(BaseModel):
    session_name: str


@app.post("/api/session/start")
async def start_session(req: StartSessionRequest):
    session = sessions.create_session(req.session_name)
    local_ip = get_local_ip()
    join_url = f"http://{local_ip}:8000/join/{session.session_id}"
    qr_data = make_qr_data_url(join_url)
    return {
        "session_id": session.session_id,
        "session_name": session.session_name,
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

    # Notify DM console
    await session.notify_dm({
        "type": "player_updated",
        "players": session.player_list_summary(),
        "log": session.log[-5:],
    })

    return {"status": "ok", "character_id": sheet.character_id}


# ---------------------------------------------------------------------------
# WebSocket — player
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

    # Send player their ID
    await conn.send({"type": "connected", "player_id": player_id, "session_id": session_id})

    # Notify DM
    await session.notify_dm({
        "type": "player_joined",
        "player_id": player_id,
        "players": session.player_list_summary(),
        "log": session.log[-5:],
    })

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "ping":
                await conn.send({"type": "pong"})

            # M2+: handle roll results, action declarations here

    except WebSocketDisconnect:
        session.remove_player(player_id)
        await session.notify_dm({
            "type": "player_left",
            "player_id": player_id,
            "players": session.player_list_summary(),
            "log": session.log[-5:],
        })


# ---------------------------------------------------------------------------
# WebSocket — DM console
# ---------------------------------------------------------------------------

@app.websocket("/ws/dm/{session_id}")
async def ws_dm(websocket: WebSocket, session_id: str):
    session = sessions.get_session(session_id)
    if not session:
        await websocket.close(code=4004)
        return

    await websocket.accept()
    session.register_dm(websocket)

    # Send DM current state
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

            # M2+: handle scene triggers, beat advances, roll requests here

    except WebSocketDisconnect:
        session._log("DM console disconnected.")
