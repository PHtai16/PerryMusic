"""WebSocket sync route for multi-device remote control."""

import asyncio
import logging
from enum import Enum

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

logger = logging.getLogger("perry.sync")

router = APIRouter()


class ClientRole(str, Enum):
    """Role of a connected WebSocket client."""
    HOST = "host"
    REMOTE = "remote"


class SyncMessage(BaseModel):
    """Message exchanged over the sync WebSocket."""
    type: str
    payload: dict = {}


class ConnectionManager:
    """Manages WebSocket connections for host/remote sync."""

    def __init__(self) -> None:
        self.host: WebSocket | None = None
        self.remotes: list[WebSocket] = []
        self._last_state: dict = {}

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
        # Send last known state so the remote UI is immediately in sync
        if self._last_state:
            try:
                await ws.send_json({"type": "state_sync", "payload": self._last_state})
            except Exception:
                pass

    def disconnect(self, ws: WebSocket) -> None:
        """Remove a disconnected WebSocket."""
        if ws is self.host:
            self.host = None
            logger.info("Host disconnected")
        elif ws in self.remotes:
            self.remotes.remove(ws)
            logger.info("Remote disconnected (remaining: %d)", len(self.remotes))

    async def send_to_host(self, message: dict) -> None:
        """Forward a command from a remote to the host."""
        if self.host:
            try:
                await self.host.send_json(message)
            except Exception:
                logger.warning("Failed to send command to host")

    async def broadcast_to_remotes(self, message: dict) -> None:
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
            self.remotes.remove(ws)

    async def broadcast_to_all(self, message: dict) -> None:
        """Broadcast a message to host and all remotes."""
        if self.host:
            try:
                await self.host.send_json(message)
            except Exception:
                pass
        await self.broadcast_to_remotes(message)


manager = ConnectionManager()


@router.websocket("/ws/sync")
async def websocket_sync(ws: WebSocket) -> None:
    """WebSocket endpoint for host/remote synchronization.

    First client becomes host, subsequent clients become remotes.
    Host sends state updates, remotes send commands.
    """
    # Determine role: first connection = host, rest = remote
    if not manager.host_connected:
        role = ClientRole.HOST
        await manager.connect_host(ws)
        await ws.send_json({"type": "role_assigned", "payload": {"role": "host"}})
    else:
        role = ClientRole.REMOTE
        await manager.connect_remote(ws)
        await ws.send_json({"type": "role_assigned", "payload": {"role": "remote"}})

    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type", "")

            if role == ClientRole.HOST:
                # Host sends state updates → broadcast to all remotes
                if msg_type == "state_sync":
                    await manager.broadcast_to_remotes(data)
                elif msg_type == "toast":
                    await manager.broadcast_to_remotes(data)
            elif role == ClientRole.REMOTE:
                # Remote sends commands → forward to host
                if msg_type == "command":
                    await manager.send_to_host(data)
                elif msg_type == "add_link":
                    # Remote wants to add a song/playlist link
                    await manager.send_to_host(data)

    except WebSocketDisconnect:
        manager.disconnect(ws)
        # If host disconnects, notify remotes
        if role == ClientRole.HOST:
            await manager.broadcast_to_remotes({
                "type": "host_disconnected",
                "payload": {},
            })
    except Exception as exc:
        logger.error("WebSocket error for %s: %s", role.value, exc)
        manager.disconnect(ws)
