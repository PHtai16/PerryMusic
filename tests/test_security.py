"""Security regression tests covering SSRF, origin checks, headers, and access controls."""

from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import socket

import httpx
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import app
from app.core.security import (
    is_local_client,
    is_public_ip,
    is_same_origin_websocket,
    validate_public_http_url,
)
from app.routes import audio as audio_route
from app.routes import background as background_route
from app.routes.sync import manager as sync_manager
from app.services.audio_service import YDL_OPTS
from app.services.background_service import BackgroundService
from app.services.spotify_service import is_spotify_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1/song.mp3",
        "http://localhost/song.mp3",
        "http://169.254.169.254/latest/meta-data/song.mp3",
        "http://10.0.0.1/song.mp3",
        "http://172.16.0.1/song.mp3",
        "http://192.168.1.10/song.mp3",
        "http://[::1]/song.mp3",
        "http://[::ffff:127.0.0.1]/song.mp3",
        "http://router.local/song.mp3",
        "http://metadata.google.internal/song.mp3",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://example.com/song.mp3",
        "http://user:pass@1.1.1.1/song.mp3",
        "http://1.1.1.1/\r\ninjected",
        "",
    ],
)
def test_validate_public_http_url_blocks_unsafe_targets(bad_url: str) -> None:
    """Verifies SSRF validator rejects local, private, metadata, and non-HTTP URLs."""
    with pytest.raises(ValueError):
        validate_public_http_url(bad_url)


def test_validate_public_http_url_blocks_private_dns_resolution() -> None:
    """Rejects hostnames whose DNS records resolve to private or loopback IPs."""
    fake_addrinfo = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80)),
    ]
    with patch("app.core.security.socket.getaddrinfo", return_value=fake_addrinfo):
        with pytest.raises(ValueError, match="IP nội bộ"):
            validate_public_http_url("https://rebind.example.org/track.mp3")


def test_validate_public_http_url_allows_public_ip() -> None:
    """Allows globally routable HTTPS targets."""
    assert validate_public_http_url("https://1.1.1.1/audio.mp3") == "https://1.1.1.1/audio.mp3"
    assert is_public_ip("1.1.1.1") is True
    assert is_public_ip("192.168.1.1") is False
    assert is_public_ip("::ffff:10.0.0.1") is False


def test_ydl_opts_enforces_tls_verification() -> None:
    """Ensures yt-dlp options do not disable TLS verification or prefer HTTP."""
    assert YDL_OPTS.get("nocheckcertificate") is not True
    assert YDL_OPTS.get("prefer_insecure") is not True


def test_spotify_domain_exact_matching() -> None:
    """Prevents lookalike domains from matching Spotify checks."""
    assert is_spotify_url("https://open.spotify.com/track/12345") is True
    assert is_spotify_url("https://spotify.link/abc123") is True
    assert is_spotify_url("https://evil-spotify.com/track/12345") is False
    assert is_spotify_url("https://spotify.com.attacker.net/track/12345") is False


def test_security_headers_present_on_responses() -> None:
    """Confirms standard hardening headers are attached to HTTP responses."""
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "no-referrer"
    assert "content-security-policy" in res.headers
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]


def test_api_blocks_ssrf_urls() -> None:
    """Verifies resolve, get_audio, and stream reject internal network URLs."""
    client = TestClient(app)
    for endpoint in ("/api/resolve", "/api/get_audio", "/api/stream"):
        res = client.get(endpoint, params={"url": "http://127.0.0.1:6868/secret.mp3"})
        assert res.status_code == 400
        assert res.json()["status"] == "error"


def test_stream_blocks_ssrf_redirect_hop() -> None:
    """Verifies /api/stream rejects redirects pointing to internal addresses."""
    fake_info = {
        "audio_url": "https://1.1.1.1/start.mp3",
        "title": "Test",
        "thumbnail": "",
        "http_headers": {},
        "ext": "mp3",
    }
    redirect_response = httpx.Response(
        status_code=302,
        headers={"location": "http://127.0.0.1/internal.mp3"},
    )
    mock_client = MagicMock()
    mock_client.build_request.return_value = httpx.Request("GET", "https://1.1.1.1/start.mp3")
    mock_client.send = AsyncMock(return_value=redirect_response)
    mock_client.aclose = AsyncMock()

    with (
        patch.object(audio_route.audio_service, "get_cached", return_value=fake_info),
        patch("app.routes.audio.httpx.AsyncClient", return_value=mock_client),
    ):
        client = TestClient(app)
        res = client.get("/api/stream", params={"url": "https://1.1.1.1/start.mp3"})
        assert res.status_code == 400
        assert res.json()["status"] == "error"
        mock_client.aclose.assert_awaited_once()


def test_resolve_does_not_leak_internal_exception_details() -> None:
    """Ensures unexpected 500 errors hide internal stack or path details."""
    with patch(
        "app.routes.audio.audio_service.resolve_url",
        side_effect=RuntimeError("C:\\secret\\internal\\trace"),
    ):
        client = TestClient(app)
        res = client.get("/api/resolve", params={"url": "https://1.1.1.1/song.mp3"})
        assert res.status_code == 500
        body = res.json()
        assert body["status"] == "error"
        assert "C:\\secret" not in body["message"]


def test_shutdown_blocks_non_local_clients() -> None:
    """Verifies /api/shutdown rejects requests from non-loopback clients."""
    assert is_local_client("127.0.0.1") is True
    assert is_local_client("::1") is True
    assert is_local_client("::ffff:127.0.0.1") is True
    assert is_local_client("192.168.1.55") is False
    assert is_local_client("testclient") is False
    assert is_local_client(None) is False

    client = TestClient(app)
    res = client.post("/api/shutdown")
    assert res.status_code == 403
    assert res.json()["status"] == "error"


def test_websocket_origin_validation_and_command_filtering() -> None:
    """Blocks cross-origin WebSocket handshakes and filters malicious remote payloads."""
    assert is_same_origin_websocket("http://127.0.0.1:6868", "127.0.0.1:6868") is True
    assert is_same_origin_websocket("https://evil.example", "127.0.0.1:6868") is False
    assert is_same_origin_websocket(None, "127.0.0.1:6868") is True

    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            "/ws/sync",
            headers={"origin": "https://evil.example"},
        ):
            pass
    assert exc_info.value.code == 1008

    sync_manager.host = None
    sync_manager.remotes.clear()
    with client.websocket_connect("/ws/sync") as ws_host:
        assert ws_host.receive_json()["payload"]["role"] == "host"
        with client.websocket_connect("/ws/sync") as ws_remote:
            assert ws_remote.receive_json()["payload"]["role"] == "remote"
            assert ws_host.receive_json()["type"] == "remote_count"
            ws_remote.send_json({"type": "command", "payload": {"action": "evalEvil"}})
            ws_remote.send_json({"type": "add_link", "payload": {"url": "http://127.0.0.1/a.mp3"}})
            ws_remote.send_json({"type": "command", "payload": {"action": "togglePlay"}})
            forwarded = ws_host.receive_json()
            assert forwarded == {"type": "command", "payload": {"action": "togglePlay"}}


def test_background_upload_enforces_streaming_size_limit(tmp_path: Path) -> None:
    """Rejects uploads larger than MAX_BACKGROUND_SIZE_BYTES with HTTP 413."""
    test_service = BackgroundService(storage_dir=tmp_path / "bg_limit")
    with (
        patch.object(background_route, "background_service", test_service),
        patch.object(background_route, "MAX_BACKGROUND_SIZE_BYTES", 64),
    ):
        client = TestClient(app)
        oversized = b"\x89PNG\r\n\x1a\n" + b"\x00" * 128
        res = client.post(
            "/api/background",
            files={"file": ("big.png", BytesIO(oversized), "image/png")},
        )
        assert res.status_code == 413
        assert res.json()["status"] == "error"


def test_background_metadata_blocks_path_traversal(tmp_path: Path) -> None:
    """Prevents tampered metadata.json from reading files outside storage_dir."""
    storage = tmp_path / "bg_safe"
    service = BackgroundService(storage_dir=storage)
    outside_secret = tmp_path / "secret.txt"
    outside_secret.write_text("sensitive", encoding="utf-8")

    service.metadata_file.write_text(
        '{"original_filename":"a.png","stored_filename":"../secret.txt","mime_type":"image/png","size_bytes":9,"updated_at":1.0}',
        encoding="utf-8",
    )
    assert service.get_current_background() is None
