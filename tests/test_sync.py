"""Tests for mobile remote page, 4-digit PIN pairing, QR API, and WebSocket commands."""

from unittest.mock import MagicMock, patch
import sys

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import app, install_windows_loop_exception_handler
from app.routes import sync as sync_route
from app.routes.sync import WS_UNAUTHORIZED_CODE, manager as sync_manager


@pytest.fixture(autouse=True)
def reset_sync_manager() -> None:
    """Resets WebSocket manager state before each test."""
    sync_manager.host = None
    sync_manager.remotes.clear()
    sync_manager._last_state = {}
    sync_manager._pin_failures.clear()
    sync_manager.pin = "1234"


def test_sync_role_assignment() -> None:
    """Verifies legacy first-host / second-remote role assignment."""
    client = TestClient(app)
    with client.websocket_connect("/ws/sync") as ws_host:
        data = ws_host.receive_json()
        assert data["type"] == "role_assigned"
        assert data["payload"]["role"] == "host"

        with client.websocket_connect("/ws/sync") as ws_remote:
            remote_data = ws_remote.receive_json()
            assert remote_data["type"] == "role_assigned"
            assert remote_data["payload"]["role"] == "remote"


def test_remote_page_renders() -> None:
    """Confirms /remote returns mobile remote control HTML with PIN screen."""
    client = TestClient(app)
    res = client.get("/remote")
    assert res.status_code == 200
    assert "Perry Remote" in res.text
    assert 'id="remote-seek"' in res.text
    assert 'id="remote-volume"' in res.text
    assert 'id="pin-input"' in res.text


def test_remote_info_and_rotate_pin_local_only() -> None:
    """Verifies QR/PIN endpoints reject remote clients and work for local PC."""
    client = TestClient(app)
    denied = client.get("/api/remote/info")
    assert denied.status_code == 403

    denied_rotate = client.post("/api/remote/rotate-pin")
    assert denied_rotate.status_code == 403

    with patch.object(sync_route, "is_local_client", return_value=True):
        ok = client.get("/api/remote/info")
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "success"
        assert body["pin"] == "1234"
        assert "/remote?pin=1234" in body["remote_url"]
        assert "<svg" in body["qr_svg"]

        rotated = client.post("/api/remote/rotate-pin")
        assert rotated.status_code == 200
        rotated_body = rotated.json()
        assert len(rotated_body["pin"]) == 4
        assert rotated_body["pin"].isdigit()
        assert rotated_body["pin"] == sync_manager.pin


def test_remote_websocket_requires_valid_pin() -> None:
    """Rejects remote WebSocket connections missing or failing the 4-digit PIN."""
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as missing_exc:
        with client.websocket_connect("/ws/sync?role=remote") as ws:
            ws.receive_json()
    assert missing_exc.value.code == WS_UNAUTHORIZED_CODE

    with pytest.raises(WebSocketDisconnect) as wrong_exc:
        with client.websocket_connect("/ws/sync?role=remote&pin=9999") as ws:
            ws.receive_json()
    assert wrong_exc.value.code == WS_UNAUTHORIZED_CODE


def test_remote_websocket_commands_clamped_and_forwarded() -> None:
    """Verifies play/pause, seek, seekDelta, setVolume, and toggleMute reach host cleanly."""
    client = TestClient(app)
    with client.websocket_connect("/ws/sync?role=host") as ws_host:
        assert ws_host.receive_json()["payload"]["role"] == "host"

        with client.websocket_connect("/ws/sync?role=remote&pin=1234") as ws_remote:
            assigned = ws_remote.receive_json()
            assert assigned["type"] == "role_assigned"
            assert assigned["payload"]["role"] == "remote"
            assert assigned["payload"]["hostConnected"] is True

            count_msg = ws_host.receive_json()
            assert count_msg == {"type": "remote_count", "payload": {"count": 1}}

            ws_remote.send_json({"type": "command", "payload": {"action": "togglePlay"}})
            assert ws_host.receive_json() == {"type": "command", "payload": {"action": "togglePlay"}}

            ws_remote.send_json({"type": "command", "payload": {"action": "seekDelta", "delta": 10}})
            assert ws_host.receive_json() == {
                "type": "command",
                "payload": {"action": "seekDelta", "delta": 10.0},
            }

            ws_remote.send_json({"type": "command", "payload": {"action": "seek", "position": 1.5}})
            assert ws_host.receive_json() == {
                "type": "command",
                "payload": {"action": "seek", "position": 1.0},
            }

            ws_remote.send_json({"type": "command", "payload": {"action": "setVolume", "volume": 0.45}})
            assert ws_host.receive_json() == {
                "type": "command",
                "payload": {"action": "setVolume", "volume": 0.45},
            }

            ws_remote.send_json({"type": "command", "payload": {"action": "toggleMute"}})
            assert ws_host.receive_json() == {"type": "command", "payload": {"action": "toggleMute"}}


def test_remote_pin_rate_limit_blocks_brute_force() -> None:
    """Locks out PIN verification after repeated invalid attempts from one client."""
    for _ in range(10):
        assert sync_manager.verify_pin("0000", "192.168.1.99") is False
    assert sync_manager.verify_pin("1234", "192.168.1.99") is False
    assert sync_manager.verify_pin("1234", "192.168.1.100") is True


def test_windows_loop_handler_suppresses_only_winerror_10054() -> None:
    """Verifies WinError 10054 is ignored while other loop exceptions still propagate."""
    fake_loop = MagicMock()
    fallback = MagicMock()
    fake_loop.get_exception_handler.return_value = fallback

    with patch.object(sys, "platform", "win32"):
        install_windows_loop_exception_handler(fake_loop)

    installed = fake_loop.set_exception_handler.call_args[0][0]

    reset_exc = ConnectionResetError("closed")
    reset_exc.winerror = 10054
    installed(fake_loop, {"exception": reset_exc})
    fallback.assert_not_called()

    other_exc = RuntimeError("unexpected")
    installed(fake_loop, {"exception": other_exc})
    fallback.assert_called_once_with(fake_loop, {"exception": other_exc})


def test_remote_controls_still_reach_primary_host_after_second_host_closes() -> None:
    """Prevents orphaned host bug when a second host tab connects and disconnects."""
    client = TestClient(app)
    with client.websocket_connect("/ws/sync?role=host") as ws_host1:
        assert ws_host1.receive_json()["payload"]["role"] == "host"
        with client.websocket_connect("/ws/sync?role=host") as ws_host2:
            assert ws_host2.receive_json()["payload"]["role"] == "host"

        with client.websocket_connect("/ws/sync?role=remote&pin=1234") as ws_remote:
            assert ws_remote.receive_json()["payload"]["role"] == "remote"
            assert ws_host1.receive_json()["type"] == "remote_count"
            ws_remote.send_json({"type": "command", "payload": {"action": "togglePlay"}})
            assert ws_host1.receive_json() == {"type": "command", "payload": {"action": "togglePlay"}}


def test_remote_command_without_host_returns_toast_feedback() -> None:
    """Notifies remote client when no PC host tab is connected to receive commands."""
    client = TestClient(app)
    with client.websocket_connect("/ws/sync?role=remote&pin=1234") as ws_remote:
        assigned = ws_remote.receive_json()
        assert assigned["payload"]["hostConnected"] is False
        ws_remote.send_json({"type": "command", "payload": {"action": "togglePlay"}})
        feedback = ws_remote.receive_json()
        assert feedback["type"] == "toast"
        assert "PC" in feedback["payload"]["text"]
