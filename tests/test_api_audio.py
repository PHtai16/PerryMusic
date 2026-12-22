"""Integration tests for audio API routes."""

from unittest.mock import AsyncMock, patch
from starlette.testclient import TestClient

from app import app
from app.models.audio import AudioTrack, PlaylistResponse


def test_api_get_audio_success() -> None:
    """Tests /api/get_audio returns 200 and stream proxy URL."""
    fake_info = {
        "title": "Test Track",
        "audio_url": "https://upstream.example.com/audio.webm",
        "thumbnail": "https://example.com/thumb.jpg",
        "duration": 180,
    }
    with patch("app.routes.audio.audio_service.extract_audio_info", new=AsyncMock(return_value=fake_info)):
        client = TestClient(app)
        response = client.get("/api/get_audio?url=https://youtube.com/watch?v=test1234")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["title"] == "Test Track"
        assert "/api/stream?url=" in data["audio_url"]


def test_api_get_audio_failure() -> None:
    """Tests /api/get_audio returns 400 when extraction fails."""
    with patch("app.routes.audio.audio_service.extract_audio_info", side_effect=ValueError("Invalid URL")):
        client = TestClient(app)
        response = client.get("/api/get_audio?url=https://example.com/bad_url")
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert "Invalid URL" in data["message"]


def test_api_get_playlist_success() -> None:
    """Tests /api/get_playlist returns structured playlist response."""
    fake_playlist = PlaylistResponse(
        status="success",
        playlist_title="Cool Album",
        tracks=[
            AudioTrack(title="Track 1", url="https://youtube.com/watch?v=1"),
            AudioTrack(title="Track 2", url="https://youtube.com/watch?v=2"),
        ],
    )
    with patch("app.routes.audio.audio_service.extract_playlist_info", new=AsyncMock(return_value=fake_playlist)):
        client = TestClient(app)
        response = client.get("/api/get_playlist?url=https://youtube.com/playlist?list=123")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["playlist_title"] == "Cool Album"
        assert len(data["tracks"]) == 2


def test_favicon_endpoint() -> None:
    """Verifies /favicon.ico returns 204 No Content."""
    client = TestClient(app)
    response = client.get("/favicon.ico")
    assert response.status_code == 204


def test_api_resolve_track() -> None:
    """Tests /api/resolve returning single track info."""
    fake_track = {
        "status": "success",
        "type": "track",
        "title": "Single Song",
        "audio_url": "/api/stream?url=https%3A%2F%2Fyoutube.com%2Fwatch%3Fv%3D123",
        "thumbnail": "https://example.com/thumb.jpg",
    }
    with patch("app.routes.audio.audio_service.resolve_url", new=AsyncMock(return_value=fake_track)):
        client = TestClient(app)
        response = client.get("/api/resolve?url=https://youtube.com/watch?v=123")
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "track"
        assert data["title"] == "Single Song"


def test_api_resolve_playlist() -> None:
    """Tests /api/resolve returning playlist album info."""
    fake_album = {
        "status": "success",
        "type": "playlist",
        "title": "30 Tracks Album",
        "thumbnail": "https://example.com/album.jpg",
        "tracks": [
            {"title": f"Song {i}", "url": f"https://example.com/song{i}"}
            for i in range(30)
        ],
    }
    with patch("app.routes.audio.audio_service.resolve_url", new=AsyncMock(return_value=fake_album)):
        client = TestClient(app)
        response = client.get("/api/resolve?url=https://soundcloud.com/photoways")
        assert response.status_code == 200
        data = response.json()
        assert data["type"] == "playlist"
        assert len(data["tracks"]) == 30


