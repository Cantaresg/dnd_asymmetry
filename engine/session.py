"""
Session state for the Asymmetric RPG Engine.
Manages player connections, WebSocket hubs, and session lifecycle.
"""
from __future__ import annotations
import uuid
import time
from typing import Optional
from fastapi import WebSocket
from engine.schemas.character import CharacterSheet


class PlayerConnection:
    """Represents one connected player: their WebSocket + character sheet."""

    def __init__(self, player_id: str, websocket: WebSocket):
        self.player_id: str = player_id
        self.websocket: WebSocket = websocket
        self.character: Optional[CharacterSheet] = None
        self.connected: bool = True

    async def send(self, message: dict) -> None:
        """Send a JSON message to this player's device."""
        if self.connected:
            try:
                await self.websocket.send_json(message)
            except Exception:
                self.connected = False

    @property
    def display_name(self) -> str:
        if self.character:
            return f"{self.character.player_name} → {self.character.character_name}"
        return f"[unnamed] ({self.player_id[:8]})"


class DMConnection:
    """Represents the DM's WebSocket connection."""

    def __init__(self, websocket: WebSocket):
        self.websocket: WebSocket = websocket
        self.connected: bool = True

    async def send(self, message: dict) -> None:
        if self.connected:
            try:
                await self.websocket.send_json(message)
            except Exception:
                self.connected = False


class GameSession:
    """
    All runtime state for one active session.
    Created when the DM starts a session; destroyed when the DM ends it.
    """

    def __init__(self, session_id: str, session_name: str):
        self.session_id: str = session_id
        self.session_name: str = session_name
        self.players: dict[str, PlayerConnection] = {}   # player_id → connection
        self.dm: Optional[DMConnection] = None
        self.campaign = None          # populated in M2 when DM loads a campaign
        self.active_scene = None      # populated in M2
        self.current_beat: int = 0
        self.log: list[str] = []      # session event log, DM-facing
        self.stacked_challenges: dict[str, dict] = {}
        self.stacked_tokens: dict[str, dict] = {}
        self.speech_log: list[dict] = []
        self.speech_seq: int = 0
        self.speech_buffers: dict[str, dict] = {}  # source_key -> rolling PCM+meta

    def add_player(self, player_id: str, websocket: WebSocket) -> PlayerConnection:
        conn = PlayerConnection(player_id, websocket)
        self.players[player_id] = conn
        self._log(f"Player joined: {player_id[:8]}")
        return conn

    def remove_player(self, player_id: str) -> None:
        if player_id in self.players:
            name = self.players[player_id].display_name
            del self.players[player_id]
            self._log(f"Player disconnected: {name}")

    def register_dm(self, websocket: WebSocket) -> DMConnection:
        self.dm = DMConnection(websocket)
        self._log("DM console connected.")
        return self.dm

    def assign_character(self, player_id: str, sheet: CharacterSheet) -> None:
        if player_id in self.players:
            self.players[player_id].character = sheet
            self._log(
                f"{sheet.player_name} is playing {sheet.character_name} "
                f"({sheet.system})"
            )

    async def broadcast_to_players(self, message: dict) -> None:
        """Send the same message to every connected player."""
        for conn in list(self.players.values()):
            await conn.send(message)

    async def send_to_player(self, player_id: str, message: dict) -> bool:
        conn = self.players.get(player_id)
        if not conn:
            return False
        await conn.send(message)
        return True

    async def notify_dm(self, message: dict) -> None:
        if self.dm:
            await self.dm.send(message)

    def player_list_summary(self) -> list[dict]:
        return [
            {
                "player_id": pid,
                "display_name": conn.display_name,
                "connected": conn.connected,
                "has_character": conn.character is not None,
                "color": conn.character.color if conn.character else "#888",
                "icon": conn.character.icon if conn.character else "?",
            }
            for pid, conn in self.players.items()
        ]

    def _log(self, message: str) -> None:
        from datetime import datetime
        entry = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
        self.log.append(entry)
        print(entry)  # echo to server stdout during development

    def source_display_name(self, source_type: str, source_id: str) -> str:
        if source_type == "dm":
            return "DM"
        conn = self.players.get(source_id)
        if not conn:
            return f"Player {source_id[:8]}"
        if conn.character:
            return conn.character.player_name or conn.display_name
        return conn.display_name

    def add_speech_entry(
        self,
        *,
        source_type: str,
        source_id: str,
        ts_start_ms: int,
        ts_end_ms: int,
        raw_text: str,
        clean_text: str,
        confidence: float,
        status: str = "final",
    ) -> dict:
        self.speech_seq += 1
        entry = {
            "id": self.speech_seq,
            "ts_start": ts_start_ms,
            "ts_end": ts_end_ms,
            "source_type": source_type,
            "source_id": source_id,
            "display_name": self.source_display_name(source_type, source_id),
            "raw_text": raw_text,
            "clean_text": clean_text,
            "confidence": confidence,
            "status": status,
            "created_at": int(time.time() * 1000),
        }
        self.speech_log.append(entry)
        # Keep bounded memory usage.
        if len(self.speech_log) > 2000:
            self.speech_log = self.speech_log[-1500:]
        return entry

    def speech_log_since(self, last_id: int = 0) -> list[dict]:
        return [x for x in self.speech_log if int(x.get("id", 0)) > int(last_id or 0)]


class SessionManager:
    """
    Registry of all active sessions.
    Singleton — one instance shared across the FastAPI app via dependency injection.
    """

    def __init__(self):
        self._sessions: dict[str, GameSession] = {}

    def create_session(self, name: str) -> GameSession:
        session_id = uuid.uuid4().hex[:8].upper()
        session = GameSession(session_id=session_id, session_name=name)
        self._sessions[session_id] = session
        print(f"Session created: {session_id} — {name}")
        return session

    def get_session(self, session_id: str) -> Optional[GameSession]:
        return self._sessions.get(session_id)

    def list_sessions(self) -> list[dict]:
        return [
            {
                "session_id": s.session_id,
                "name": s.session_name,
                "player_count": len(s.players),
            }
            for s in self._sessions.values()
        ]

    def close_session(self, session_id: str) -> None:
        if session_id in self._sessions:
            del self._sessions[session_id]
            print(f"Session closed: {session_id}")
