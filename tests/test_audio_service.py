"""Unit tests for AudioService extraction and caching logic."""

from unittest.mock import AsyncMock, patch

import pytest

from app.models.audio import AudioTrack
from app.services.audio_service import (
    AudioService,
    DIRECT_AUDIO_REGEX,
    YDL_OPTS,
    _build_stream_payload,
    _normalize_playlist_tracks,
)


def test_direct_audio_regex() -> None:
    """Verifies direct audio regex matches common audio extensions."""
    assert DIRECT_AUDIO_REGEX.search("https://example.com/song.mp3") is not None
    assert DIRECT_AUDIO_REGEX.search("https://example.com/song.m4a?token=123") is not None
    assert DIRECT_AUDIO_REGEX.search("https://example.com/track.flac") is not None
    assert DIRECT_AUDIO_REGEX.search("https://youtube.com/watch?v=123") is None


def test_ydl_opts_does_not_force_broken_player_client() -> None:
    """Ensures YDL_OPTS does not hardcode deprecated android/web player clients."""
    assert "extractor_args" not in YDL_OPTS


def test_build_stream_payload_uses_requested_formats_fallback() -> None:
    """Extracts audio URL from requested_formats when top-level url is absent."""
    info = {
        "title": "Dual Format Video",
        "requested_formats": [
            {"url": "https://cdn.example.com/video.mp4", "acodec": "none", "vcodec": "avc1"},
            {"url": "https://cdn.example.com/audio.webm", "acodec": "opus", "vcodec": "none"},
        ],
    }
    payload = _build_stream_payload(info)
    assert payload["audio_url"] == "https://cdn.example.com/audio.webm"
    assert payload["title"] == "Dual Format Video"


def test_build_stream_payload_raises_when_no_stream_url() -> None:
    """Raises clear ValueError when yt-dlp returns metadata with no playable URL."""
    with pytest.raises(ValueError, match="luồng âm thanh"):
        _build_stream_payload({"title": "Images Only"})


def test_normalize_playlist_tracks_preserves_non_youtube_urls() -> None:
    """Avoids prepending YouTube watch URL to non-YouTube playlist entry IDs."""
    sc_entries = [
        {"id": "12345", "title": "Broken SC Entry"},
        {"id": "67890", "title": "Valid SC Track", "webpage_url": "https://soundcloud.com/artist/song"},
    ]
    tracks = _normalize_playlist_tracks(sc_entries, "https://soundcloud.com/artist/sets/mix")
    assert len(tracks) == 1
    assert tracks[0]["url"] == "https://soundcloud.com/artist/song"

    yt_entries = [{"id": "dQw4w9WgXcQ", "title": "YT Song"}]
    yt_tracks = _normalize_playlist_tracks(yt_entries, "https://www.youtube.com/playlist?list=PL123")
    assert len(yt_tracks) == 1
    assert yt_tracks[0]["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_audio_service_cache() -> None:
    """Tests cache setting, retrieval, and LRU pruning."""
    service = AudioService(max_cache_size=2)
    service.set_cached("url1", {"title": "Song 1"})
    service.set_cached("url2", {"title": "Song 2"})

    assert service.get_cached("url1") == {"title": "Song 1"}
    assert service.get_cached("url2") == {"title": "Song 2"}

    service.set_cached("url3", {"title": "Song 3"})
    assert service.get_cached("url1") is None
    assert service.get_cached("url2") == {"title": "Song 2"}
    assert service.get_cached("url3") == {"title": "Song 3"}


@pytest.mark.asyncio
async def test_extract_direct_audio() -> None:
    """Tests instant resolution of direct media files without external calls."""
    service = AudioService()
    url = "https://cdn.example.com/music/summer_vibes.mp3"
    info = await service.extract_audio_info(url)

    assert info["audio_url"] == url
    assert info["title"] == "summer_vibes.mp3"
    assert service.get_cached(url) is not None


@pytest.mark.asyncio
async def test_resolve_direct_audio() -> None:
    """Tests resolve_url classifying direct media file as single track."""
    service = AudioService()
    url = "https://cdn.example.com/music/summer_vibes.mp3"
    result = await service.resolve_url(url)

    assert result["status"] == "success"
    assert result["type"] == "track"
    assert result["title"] == "summer_vibes.mp3"
    assert "/api/stream?url=" in result["audio_url"]


@pytest.mark.asyncio
async def test_resolve_handles_generator_entries() -> None:
    """Ensures resolve_url handles generator entries returned by yt-dlp."""
    service = AudioService()
    fake_flat = {
        "title": "Test Playlist",
        "extractor_key": "YoutubeTab",
        "entries": (
            item
            for item in [
                {"id": "vid1", "title": "Song 1"},
                {"id": "vid2", "title": "Song 2"},
            ]
        ),
    }
    with patch.object(service, "_extract_flat_info", return_value=fake_flat):
        result = await service.resolve_url("https://www.youtube.com/playlist?list=PL123")
        assert result["type"] == "playlist"
        assert len(result["tracks"]) == 2
        assert result["tracks"][0]["url"] == "https://www.youtube.com/watch?v=vid1"


@pytest.mark.asyncio
async def test_resolve_spotify_short_link_and_reject_unsupported_spotify() -> None:
    """Resolves shortened spotify.link URLs and rejects unsupported Spotify entity types."""
    service = AudioService()
    canonical = "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"
    fake_meta = AudioTrack(title="Rick Astley - Never Gonna Give You Up", url=canonical)
    fake_stream = {
        "audio_url": "https://cdn.example.com/stream.webm",
        "title": "YT Title",
        "thumbnail": "https://cdn.example.com/thumb.jpg",
        "http_headers": {},
        "duration": 212,
        "ext": "webm",
    }

    with (
        patch(
            "app.services.audio_service.spotify_service.resolve_canonical_url",
            new=AsyncMock(return_value=canonical),
        ),
        patch(
            "app.services.audio_service.spotify_service.get_track_metadata",
            new=AsyncMock(return_value=fake_meta),
        ),
        patch.object(service, "_extract_ydl", return_value=fake_stream),
    ):
        result = await service.resolve_url("https://spotify.link/short123")
        assert result["type"] == "track"
        assert result["title"] == "Rick Astley - Never Gonna Give You Up"

    with patch(
        "app.services.audio_service.spotify_service.resolve_canonical_url",
        new=AsyncMock(return_value="https://open.spotify.com/artist/0gxyHStUsqpMadRV0Di1Qt"),
    ):
        with pytest.raises(ValueError, match="không phải bài hát"):
            await service.resolve_url("https://open.spotify.com/artist/0gxyHStUsqpMadRV0Di1Qt")

