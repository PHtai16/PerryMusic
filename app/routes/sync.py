"""WebSocket sync route for multi-device remote control."""

from enum import Enum
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from app.core.security import is_same_origin_websocket, validate_public_http_url

logger = logging.getLogger("perry.sync")

router = APIRouter()

MAX_REMOTES: int = 20
ALLOWED_REMOTE_ACTIONS: frozenset[str] = frozenset({
    "togglePlay",
    "nextSong",
    "prevSong",
    "changeVolume",
    "seek",
    "toggleLoop",
    "toggleLike",
    "toggleTheme",
    "clearQueue",
    "clearHistory",
    "jumpToTrack",
    "removeFromQueue",
})


class ClientRole(str, Enum):
    """Role of a connected WebSocket client."""

    HOST = "host"
    REMOTE = "remote"


class SyncMessage(BaseModel):
    """Message exchanged over the sync WebSocket."""

    type: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class ConnectionManager:
    """Manages WebSocket connections for host/remote sync."""

    def __init__(self) -> None:
        self.host: WebSocket | None = None
        self.remotes: list[WebSocket] = []
        self._last_state: dict[str, Any] = {}

    @property
    def host_connected(self) -> bool:
        """Check if a host is currently connected."""
        return self.host is not None

    async def connect_host(self, ws: WebSocket) -> None:
        """Register a WebSocket as the host."""
        await ws.accept()
        self.host = ws
        logger.info("Host connected from %s", ws.client.host if ws.client else "unknown")

    async def connect_remote(self, ws: WebSocket) -> None:
        """Register a WebSocket as a remote controller."""
        await ws.accept()
        self.remotes.append(ws)
        logger.info(
            "Remote connected from %s (total remotes: %d)",
            ws.client.host if ws.client else "unknown",
            len(self.remotes),
        )
        if self._last_state:
            try:
                await ws.send_json({"type": "state_sync", "payload": self._last_state})
            except Exception:
                logger.debug("Failed to push initial state_sync to remote")

    def disconnect(self, ws: WebSocket) -> None:
        """Remove a disconnected WebSocket."""
        if ws is self.host:
            self.host = None
            logger.info("Host disconnected")
        elif ws in self.remotes:
            self.remotes.remove(ws)
            logger.info("Remote disconnected (remaining: %d)", len(self.remotes))

    async def send_to_host(self, message: dict[str, Any]) -> None:
        """Forward a command from a remote to the host."""
        if self.host:
            try:
                await self.host.send_json(message)
            except Exception:
                logger.warning("Failed to send command to host")

    async def broadcast_to_remotes(self, message: dict[str, Any]) -> None:
        """Broadcast a state update from the host to all remotes."""
        if message.get("type") == "state_sync":
            self._last_state = message.get("payload", {})

        stale: list[WebSocket] = []
        for remote in self.remotes:
            try:
                await remote.send_json(message)
            except Exception:
                stale.append(remote)
        for ws in stale:
            if ws in self.remotes:
                self.remotes.remove(ws)

    async def broadcast_to_all(self, message: dict[str, Any]) -> None:
        """Broadcast a message to host and all remotes."""
        if self.host:
            try:
                await self.host.send_json(message)
            except Exception:
                logger.debug("Failed to broadcast message to host")
        await self.broadcast_to_remotes(message)


manager = ConnectionManager()


@router.websocket("/ws/sync")
async def websocket_sync(ws: WebSocket) -> None:
    """WebSocket endpoint for host/remote synchronization.

    First client becomes host, subsequent clients become remotes.
    Host sends state updates, remotes send validated commands.
    """
    origin = ws.headers.get("origin")
    host = ws.headers.get("host")
    if not is_same_origin_websocket(origin, host):
        logger.warning("Từ chối kết nối WebSocket khác nguồn origin=%s host=%s", origin, host)
        await ws.close(code=1008)
        return

    if not manager.host_connected:
        role = ClientRole.HOST
        await manager.connect_host(ws)
        await ws.send_json({"type": "role_assigned", "payload": {"role": "host"}})
    else:
        if len(manager.remotes) >= MAX_REMOTES:
            logger.warning("Từ chối remote mới vì đã đạt giới hạn %d kết nối.", MAX_REMOTES)
            await ws.close(code=1013)
            return
        role = ClientRole.REMOTE
        await manager.connect_remote(ws)
        await ws.send_json({"type": "role_assigned", "payload": {"role": "remote"}})

    try:
        while True:
            raw_data = await ws.receive_json()
            try:
                message = SyncMessage.model_validate(raw_data)
            except ValidationError:
                logger.warning("Bỏ qua thông điệp WebSocket không hợp lệ từ %s", role.value)
                continue

            msg_type = message.type
            payload = message.payload

            if role == ClientRole.HOST:
                if msg_type in ("state_sync", "toast"):
                    await manager.broadcast_to_remotes(message.model_dump())
            elif role == ClientRole.REMOTE:
                if msg_type == "command":
                    action = payload.get("action")
                    if isinstance(action, str) and action in ALLOWED_REMOTE_ACTIONS:
                        await manager.send_to_host(message.model_dump())
                    else:
                        logger.warning("Từ chối lệnh remote không hợp lệ: %s", action)
                elif msg_type == "add_link":
                    raw_url = payload.get("url", "")
                    try:
                        safe_url = validate_public_http_url(raw_url)
                    except ValueError as exc:
                        logger.warning("Từ chối add_link không an toàn từ remote: %s", exc)
                        continue
                    sanitized = {
                        "type": "add_link",
                        "payload": {
                            "url": safe_url,
                            "playImmediately": bool(payload.get("playImmediately", True)),
                        },
                    }
                    await manager.send_to_host(sanitized)

    except WebSocketDisconnect:
        manager.disconnect(ws)
        if role == ClientRole.HOST:
            await manager.broadcast_to_remotes({
                "type": "host_disconnected",
                "payload": {},
            })
    except Exception as exc:
        logger.error("WebSocket error for %s: %s", role.value, exc)
        manager.disconnect(ws)
