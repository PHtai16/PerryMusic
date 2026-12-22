"""WebSocket sync route and local QR/PIN endpoints for phone remote control."""

from collections import deque
from enum import Enum
import io
import logging
import secrets
import socket
import time
from typing import Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
import segno

from app.core.security import (
    is_local_client,
    is_remote_network_client,
    is_same_origin_websocket,
    validate_public_http_url,
)

logger = logging.getLogger("perry.sync")

router = APIRouter()

MAX_REMOTES: int = 20
PIN_LENGTH: int = 4
PIN_FAILURE_WINDOW_SECONDS: float = 60.0
MAX_PIN_FAILURES_PER_WINDOW: int = 10
WS_UNAUTHORIZED_CODE: int = 4001

ALLOWED_REMOTE_ACTIONS: frozenset[str] = frozenset({
    "togglePlay",
    "nextSong",
    "prevSong",
    "changeVolume",
    "setVolume",
    "toggleMute",
    "seek",
    "seekDelta",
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


class RemoteInfoResponse(BaseModel):
    """Response payload for local PC QR pairing and PIN status."""

    status: str = "success"
    pin: str
    lan_ip: str
    port: int
    remote_url: str
    qr_svg: str
    connected_remotes: int
    host_connected: bool


def get_lan_ip() -> str:
    """Detects the machine's active LAN IPv4 address with loopback fallback."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def generate_qr_svg(target_url: str) -> str:
    """Generates a clean inline SVG QR code locally without third-party APIs."""
    qr = segno.make(target_url, error="m")
    buffer = io.BytesIO()
    qr.save(
        buffer,
        kind="svg",
        xmldecl=False,
        scale=5,
        border=2,
        dark="#0f172a",
        light="#ffffff",
    )
    return buffer.getvalue().decode("utf-8")


def _sanitize_remote_command(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Validates and clamps arguments for an incoming remote control command."""
    action = payload.get("action")
    if not isinstance(action, str) or action not in ALLOWED_REMOTE_ACTIONS:
        return None

    cleaned: dict[str, Any] = {"action": action}
    match action:
        case "changeVolume":
            amount = payload.get("amount", 0)
            if not isinstance(amount, (int, float)) or isinstance(amount, bool):
                return None
            cleaned["amount"] = max(-1.0, min(1.0, float(amount)))
        case "setVolume":
            volume = payload.get("volume")
            if not isinstance(volume, (int, float)) or isinstance(volume, bool):
                return None
            cleaned["volume"] = max(0.0, min(1.0, float(volume)))
        case "seek":
            position = payload.get("position")
            if not isinstance(position, (int, float)) or isinstance(position, bool):
                return None
            cleaned["position"] = max(0.0, min(1.0, float(position)))
        case "seekDelta":
            delta = payload.get("delta")
            if not isinstance(delta, (int, float)) or isinstance(delta, bool):
                return None
            cleaned["delta"] = max(-600.0, min(600.0, float(delta)))
        case "jumpToTrack" | "removeFromQueue":
            index = payload.get("index")
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                return None
            cleaned["index"] = index
        case _:
            pass

    return cleaned


class ConnectionManager:
    """Manages WebSocket connections, PIN authentication, and state sync."""

    def __init__(self) -> None:
        self.hosts: list[WebSocket] = []
        self.remotes: list[WebSocket] = []
        self._last_state: dict[str, Any] = {}
        self.pin: str = self._generate_pin()
        self._pin_failures: dict[str, deque[float]] = {}

    @property
    def host(self) -> WebSocket | None:
        """Returns the currently active host WebSocket, if any."""
        return self.hosts[-1] if self.hosts else None

    @host.setter
    def host(self, value: WebSocket | None) -> None:
        """Sets or clears the active host list for compatibility."""
        if value is None:
            self.hosts.clear()
        else:
            self.hosts = [value]

    @staticmethod
    def _generate_pin() -> str:
        """Generates a cryptographically random 4-digit pairing PIN."""
        return f"{secrets.randbelow(10 ** PIN_LENGTH):0{PIN_LENGTH}d}"

    def _prune_failures(self, client_key: str, now: float) -> deque[float]:
        """Removes expired PIN failure timestamps outside the sliding window."""
        attempts = self._pin_failures.setdefault(client_key, deque())
        cutoff = now - PIN_FAILURE_WINDOW_SECONDS
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return attempts

    def verify_pin(self, candidate: str | None, client_key: str) -> bool:
        """Verifies a remote PIN with constant-time comparison and rate limiting."""
        now = time.monotonic()
        attempts = self._prune_failures(client_key, now)
        if len(attempts) >= MAX_PIN_FAILURES_PER_WINDOW:
            logger.warning("Tạm khóa kiểm tra PIN từ %s do nhập sai nhiều lần.", client_key)
            return False

        normalized = (candidate or "").strip()
        if len(normalized) == PIN_LENGTH and secrets.compare_digest(normalized, self.pin):
            self._pin_failures.pop(client_key, None)
            return True

        attempts.append(now)
        return False

    async def rotate_pin(self) -> str:
        """Generates a fresh 4-digit PIN and disconnects active remote sessions."""
        self.pin = self._generate_pin()
        self._pin_failures.clear()
        active_remotes = list(self.remotes)
        self.remotes.clear()
        for remote in active_remotes:
            try:
                await remote.close(code=WS_UNAUTHORIZED_CODE)
            except Exception:
                logger.debug("Failed to close remote socket during PIN rotation")
        await self.notify_host_remote_count()
        logger.info("Đã tạo mã PIN điều khiển từ xa mới.")
        return self.pin

    @property
    def host_connected(self) -> bool:
        """Check if at least one host is currently connected."""
        return len(self.hosts) > 0

    def promote_host(self, ws: WebSocket) -> None:
        """Marks an active host WebSocket as the primary command recipient."""
        if ws in self.hosts:
            self.hosts.remove(ws)
        self.hosts.append(ws)

    async def connect_host(self, ws: WebSocket) -> None:
        """Register a WebSocket as an active host."""
        await ws.accept()
        self.promote_host(ws)
        logger.info(
            "Host connected from %s (active hosts: %d)",
            ws.client.host if ws.client else "unknown",
            len(self.hosts),
        )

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
        if ws in self.hosts:
            self.hosts.remove(ws)
            logger.info("Host disconnected (remaining hosts: %d)", len(self.hosts))
        elif ws in self.remotes:
            self.remotes.remove(ws)
            logger.info("Remote disconnected (remaining: %d)", len(self.remotes))

    async def notify_host_remote_count(self) -> None:
        """Sends the current number of connected remotes to all connected hosts."""
        message = {
            "type": "remote_count",
            "payload": {"count": len(self.remotes)},
        }
        stale: list[WebSocket] = []
        for host_ws in list(self.hosts):
            try:
                await host_ws.send_json(message)
            except Exception:
                stale.append(host_ws)
        for ws in stale:
            if ws in self.hosts:
                self.hosts.remove(ws)

    async def send_to_host(self, message: dict[str, Any]) -> bool:
        """Forward a command from a remote to the active host, pruning stale sockets."""
        while self.hosts:
            target = self.hosts[-1]
            try:
                await target.send_json(message)
                return True
            except Exception:
                logger.warning("Host socket không phản hồi, đang thử host dự phòng.")
                if target in self.hosts:
                    self.hosts.remove(target)
        logger.warning("Không có máy chủ trình phát nào đang mở để nhận lệnh: %s", message.get("type"))
        return False

    async def broadcast_to_remotes(self, message: dict[str, Any]) -> None:
        """Broadcast a state update from the host to all remotes."""
        if message.get("type") == "state_sync":
            self._last_state = message.get("payload", {})

        stale: list[WebSocket] = []
        for remote in list(self.remotes):
            try:
                await remote.send_json(message)
            except Exception:
                stale.append(remote)
        for ws in stale:
            if ws in self.remotes:
                self.remotes.remove(ws)

    async def broadcast_to_all(self, message: dict[str, Any]) -> None:
        """Broadcast a message to hosts and all remotes."""
        for host_ws in list(self.hosts):
            try:
                await host_ws.send_json(message)
            except Exception:
                logger.debug("Failed to broadcast message to host")
        await self.broadcast_to_remotes(message)


manager = ConnectionManager()


def _build_remote_info(request: Request) -> RemoteInfoResponse:
    """Constructs the pairing URL, PIN, and inline SVG QR payload for the local PC."""
    lan_ip = get_lan_ip()
    port = request.url.port or 6868
    remote_url = f"http://{lan_ip}:{port}/remote?pin={manager.pin}"
    return RemoteInfoResponse(
        pin=manager.pin,
        lan_ip=lan_ip,
        port=port,
        remote_url=remote_url,
        qr_svg=generate_qr_svg(remote_url),
        connected_remotes=len(manager.remotes),
        host_connected=manager.host_connected,
    )


@router.get("/api/remote/info", response_model=RemoteInfoResponse)
async def get_remote_info(request: Request) -> JSONResponse:
    """Returns QR SVG, LAN URL, and 4-digit PIN exclusively to the local PC."""
    client_host = request.client.host if request.client else None
    if not is_local_client(client_host):
        logger.warning("Từ chối truy cập /api/remote/info từ địa chỉ ngoài cục bộ: %s", client_host)
        return JSONResponse(
            {"status": "error", "message": "Chỉ máy chủ cục bộ mới được xem mã PIN ghép nối."},
            status_code=403,
        )
    return JSONResponse(_build_remote_info(request).model_dump())


@router.post("/api/remote/rotate-pin", response_model=RemoteInfoResponse)
async def rotate_remote_pin(request: Request) -> JSONResponse:
    """Rotates the 4-digit pairing PIN exclusively from the local PC."""
    client_host = request.client.host if request.client else None
    if not is_local_client(client_host):
        logger.warning("Từ chối đổi PIN từ địa chỉ ngoài cục bộ: %s", client_host)
        return JSONResponse(
            {"status": "error", "message": "Chỉ máy chủ cục bộ mới được đổi mã PIN."},
            status_code=403,
        )
    await manager.rotate_pin()
    return JSONResponse(_build_remote_info(request).model_dump())


@router.websocket("/ws/sync")
async def websocket_sync(ws: WebSocket) -> None:
    """WebSocket endpoint for host/remote synchronization with 4-digit PIN enforcement."""
    origin = ws.headers.get("origin")
    host = ws.headers.get("host")
    if not is_same_origin_websocket(origin, host):
        logger.warning("Từ chối kết nối WebSocket khác nguồn origin=%s host=%s", origin, host)
        await ws.close(code=1008)
        return

    client_host = ws.client.host if ws.client else None
    requested_role = (ws.query_params.get("role") or "").strip().lower()
    pin = ws.query_params.get("pin")
    requires_pin = requested_role == "remote" or is_remote_network_client(client_host)

    if requires_pin:
        if not manager.verify_pin(pin, client_host or "unknown"):
            logger.warning("Từ chối kết nối remote sai mã PIN từ %s", client_host)
            await ws.accept()
            await ws.close(code=WS_UNAUTHORIZED_CODE, reason="Invalid PIN")
            return
        if len(manager.remotes) >= MAX_REMOTES:
            logger.warning("Từ chối remote mới vì đã đạt giới hạn %d kết nối.", MAX_REMOTES)
            await ws.close(code=1013)
            return
        role = ClientRole.REMOTE
        await manager.connect_remote(ws)
        await ws.send_json({
            "type": "role_assigned",
            "payload": {"role": "remote", "hostConnected": manager.host_connected},
        })
        await manager.notify_host_remote_count()
    elif requested_role == "host" or not manager.host_connected:
        role = ClientRole.HOST
        await manager.connect_host(ws)
        await ws.send_json({
            "type": "role_assigned",
            "payload": {"role": "host", "connectedRemotes": len(manager.remotes)},
        })
        await manager.broadcast_to_remotes({"type": "host_connected", "payload": {}})
    else:
        if len(manager.remotes) >= MAX_REMOTES:
            logger.warning("Từ chối remote mới vì đã đạt giới hạn %d kết nối.", MAX_REMOTES)
            await ws.close(code=1013)
            return
        role = ClientRole.REMOTE
        await manager.connect_remote(ws)
        await ws.send_json({
            "type": "role_assigned",
            "payload": {"role": "remote", "hostConnected": manager.host_connected},
        })
        await manager.notify_host_remote_count()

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
                if msg_type == "state_sync":
                    manager.promote_host(ws)
                    await manager.broadcast_to_remotes(message.model_dump())
                elif msg_type == "toast":
                    await manager.broadcast_to_remotes(message.model_dump())
            elif role == ClientRole.REMOTE:
                if msg_type == "command":
                    sanitized_cmd = _sanitize_remote_command(payload)
                    if sanitized_cmd is not None:
                        delivered = await manager.send_to_host({"type": "command", "payload": sanitized_cmd})
                        if not delivered:
                            await ws.send_json({
                                "type": "toast",
                                "payload": {"text": "Trình phát trên PC chưa kết nối, hãy mở hoặc F5 lại trang nhạc trên PC"},
                            })
                    else:
                        logger.warning("Từ chối lệnh remote không hợp lệ: %s", payload.get("action"))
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
                    delivered = await manager.send_to_host(sanitized)
                    if not delivered:
                        await ws.send_json({
                            "type": "toast",
                            "payload": {"text": "Trình phát trên PC chưa kết nối, hãy mở hoặc F5 lại trang nhạc trên PC"},
                        })

    except WebSocketDisconnect:
        manager.disconnect(ws)
        if role == ClientRole.HOST and not manager.host_connected:
            await manager.broadcast_to_remotes({
                "type": "host_disconnected",
                "payload": {},
            })
        elif role == ClientRole.REMOTE:
            await manager.notify_host_remote_count()
    except Exception as exc:
        logger.error("WebSocket error for %s: %s", role.value, exc)
        manager.disconnect(ws)
        if role == ClientRole.REMOTE:
            await manager.notify_host_remote_count()
