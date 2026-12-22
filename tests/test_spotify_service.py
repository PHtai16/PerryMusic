"""Tests for Spotify URL detection and metadata parsing."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from app.services.spotify_service import (
    is_spotify_url,
    parse_spotify_url_type_and_id,
    SpotifyService,
)


def test_is_spotify_url() -> None:
    """Tests identification of Spotify URLs."""
    assert is_spotify_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT") is True
    assert is_spotify_url("https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3") is True
    assert is_spotify_url("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M") is True
    assert is_spotify_url("https://spotify.link/abc123") is True
    assert is_spotify_url("https://spoti.fi/xyz789") is True
    assert is_spotify_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is False
    assert is_spotify_url("https://soundcloud.com/artist/track") is False
    assert is_spotify_url("invalid_url_string") is False


def test_parse_spotify_url_type_and_id() -> None:
    """Tests extracting type and ID from Spotify links."""
    track_res = parse_spotify_url_type_and_id("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=abc")
    assert track_res == ("track", "4cOdK2wGLETKBW3PvgPWqT")

    intl_res = parse_spotify_url_type_and_id("https://open.spotify.com/intl-vi/track/4cOdK2wGLETKBW3PvgPWqT?si=abc")
    assert intl_res == ("track", "4cOdK2wGLETKBW3PvgPWqT")

    album_res = parse_spotify_url_type_and_id("https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3")
    assert album_res == ("album", "1DFixLWuPkv3KT3TnV35m3")

    playlist_res = parse_spotify_url_type_and_id("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
    assert playlist_res == ("playlist", "37i9dQZF1DXcBWIGoYBM5M")

    invalid_res = parse_spotify_url_type_and_id("https://open.spotify.com/user/someone")
    assert invalid_res is None


@pytest.mark.asyncio
async def test_spotify_service_invalid_url() -> None:
    """Tests SpotifyService error on invalid URLs."""
    service = SpotifyService()
    with pytest.raises(ValueError, match="Spotify track hợp lệ"):
        await service.get_track_metadata("https://open.spotify.com/album/12345")

    with pytest.raises(ValueError, match="Spotify album hoặc playlist hợp lệ"):
        await service.get_playlist_or_album("https://open.spotify.com/track/12345")


@pytest.mark.asyncio
async def test_spotify_service_expands_short_link() -> None:
    """Tests expanding shortened spotify.link redirect into canonical track URL."""
    service = SpotifyService()
    redirect_resp = httpx.Response(
        status_code=302,
        headers={"location": "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=xyz"},
    )
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.get = AsyncMock(return_value=redirect_resp)

    with (
        patch("app.services.spotify_service.httpx.AsyncClient", return_value=mock_client),
        patch("app.services.spotify_service.validate_public_http_url", side_effect=lambda u, **kw: u),
    ):
        resolved = await service.resolve_canonical_url("https://spotify.link/abc123")
        assert resolved == "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=xyz"
