"""Tests for Spotify URL detection and metadata parsing."""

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
    assert is_spotify_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is False
    assert is_spotify_url("https://soundcloud.com/artist/track") is False
    assert is_spotify_url("invalid_url_string") is False


def test_parse_spotify_url_type_and_id() -> None:
    """Tests extracting type and ID from Spotify links."""
    track_res = parse_spotify_url_type_and_id("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=abc")
    assert track_res == ("track", "4cOdK2wGLETKBW3PvgPWqT")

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
