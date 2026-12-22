"""Unit tests for AudioService extraction and caching logic."""

import pytest
from app.services.audio_service import AudioService, DIRECT_AUDIO_REGEX


def test_direct_audio_regex() -> None:
    """Verifies direct audio regex matches common audio extensions."""
    assert DIRECT_AUDIO_REGEX.search("https://example.com/song.mp3") is not None
    assert DIRECT_AUDIO_REGEX.search("https://example.com/song.m4a?token=123") is not None
    assert DIRECT_AUDIO_REGEX.search("https://example.com/track.flac") is not None
    assert DIRECT_AUDIO_REGEX.search("https://youtube.com/watch?v=123") is None


def test_audio_service_cache() -> None:
    """Tests cache setting, retrieval, and LRU pruning."""
    service = AudioService(max_cache_size=2)
    service.set_cached("url1", {"title": "Song 1"})
    service.set_cached("url2", {"title": "Song 2"})

    assert service.get_cached("url1") == {"title": "Song 1"}
    assert service.get_cached("url2") == {"title": "Song 2"}

    # Insert 3rd item, causing url1 to be pruned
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

