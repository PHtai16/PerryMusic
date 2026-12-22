from typing import Any
from urllib.parse import quote, urlparse
import asyncio
import re

import yt_dlp

from app.core.logging import logger
from app.core.security import validate_public_http_url
from app.models.audio import AudioTrack, PlaylistResponse
from app.services.spotify_service import (
    is_spotify_url,
    parse_spotify_url_type_and_id,
    spotify_service,
)


class YtdlLogger:
    """Filters noisy yt-dlp warnings and prevents console spam."""

    def debug(self, msg: str) -> None:
        """Ignores debug trace output."""
        pass

    def info(self, msg: str) -> None:
        """Ignores informational extraction logs."""
        pass

    def warning(self, msg: str) -> None:
        """Suppresses known harmless warnings while preserving real issues."""
        if any(
            ignored in msg
            for ignored in (
                "Overwriting params",
                "impersonation",
                "color",
            )
        ):
            return
        logger.warning("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        """Logs yt-dlp errors to standard application logger."""
        logger.error("yt-dlp: %s", msg)


AUDIO_FORMAT_SELECTOR: str = "bestaudio[protocol^=http][acodec!=none]/bestaudio[ext=mp3]/bestaudio/best"
MAX_PLAYLIST_ITEMS: int = 150
DEFAULT_PLACEHOLDER_THUMB: str = "https://via.placeholder.com/150?text=Trống"

YDL_OPTS: dict[str, Any] = {
    "format": AUDIO_FORMAT_SELECTOR,
    "noplaylist": True,
    "playlist_items": "1",
    "quiet": True,
    "skip_download": True,
    "remote_components": ["ejs:github"],
    "socket_timeout": 15,
    "geo_bypass": True,
    "logger": YtdlLogger(),
}


YDL_PLAYLIST_OPTS: dict[str, Any] = {
    "format": AUDIO_FORMAT_SELECTOR,
    "noplaylist": False,
    "playlistend": MAX_PLAYLIST_ITEMS,
    "quiet": True,
    "skip_download": True,
    "extract_flat": "in_playlist",
    "remote_components": ["ejs:github"],
    "socket_timeout": 15,
    "geo_bypass": True,
    "logger": YtdlLogger(),
}

DIRECT_AUDIO_REGEX = re.compile(r"\.(mp3|m4a|aac|flac|ogg|wav)(\?.*)?$", re.IGNORECASE)


def _is_youtube_source(source_url: str, info: dict[str, Any] | None = None) -> bool:
    """Checks whether a URL or yt-dlp info dictionary belongs to YouTube."""
    if info:
        extractor_key = str(info.get("ie_key") or info.get("extractor_key") or info.get("extractor") or "").lower()
        if "youtube" in extractor_key:
            return True
    host = (urlparse(source_url).hostname or "").lower()
    return host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")


def _extract_stream_url(info: dict[str, Any]) -> str | None:
    """Extracts a playable media stream URL from a yt-dlp info dictionary."""
    direct_url = info.get("url")
    if isinstance(direct_url, str) and direct_url.startswith(("http://", "https://")):
        return direct_url

    requested_formats = info.get("requested_formats")
    if isinstance(requested_formats, list):
        for fmt in requested_formats:
            if isinstance(fmt, dict) and fmt.get("acodec") not in (None, "none"):
                fmt_url = fmt.get("url")
                if isinstance(fmt_url, str) and fmt_url.startswith(("http://", "https://")):
                    return fmt_url
        for fmt in requested_formats:
            if isinstance(fmt, dict):
                fmt_url = fmt.get("url")
                if isinstance(fmt_url, str) and fmt_url.startswith(("http://", "https://")):
                    return fmt_url

    return None


def _build_stream_payload(info: dict[str, Any]) -> dict[str, Any]:
    """Converts a yt-dlp track info dict into the internal cached stream payload."""
    stream_url = _extract_stream_url(info)
    if not stream_url:
        raise ValueError("Không tìm thấy luồng âm thanh khả dụng từ liên kết này.")

    return {
        "audio_url": stream_url,
        "title": info.get("title", "Unknown Title"),
        "thumbnail": info.get("thumbnail") or DEFAULT_PLACEHOLDER_THUMB,
        "http_headers": info.get("http_headers", {}),
        "duration": info.get("duration"),
        "ext": info.get("ext"),
    }


def _materialize_entries(raw_entries: Any) -> list[dict[str, Any]]:
    """Safely converts a yt-dlp entries list or generator into a list of dicts."""
    if raw_entries is None:
        return []
    return [entry for entry in raw_entries if isinstance(entry, dict)]


def _resolve_entry_url(
    entry: dict[str, Any],
    source_url: str,
    parent_info: dict[str, Any] | None = None,
) -> str | None:
    """Resolves a playable webpage URL for a playlist entry without mislabeling non-YouTube IDs."""
    for candidate in (entry.get("webpage_url"), entry.get("url")):
        if isinstance(candidate, str) and candidate.startswith(("http://", "https://")):
            return candidate

    entry_id = entry.get("id") or entry.get("url")
    if isinstance(entry_id, str) and entry_id.strip():
        if _is_youtube_source(source_url, entry) or _is_youtube_source(source_url, parent_info):
            return f"https://www.youtube.com/watch?v={entry_id.strip()}"

    return None


def _extract_entry_thumbnail(entry: dict[str, Any]) -> str:
    """Extracts the best thumbnail URL available on a playlist entry."""
    thumbnails = entry.get("thumbnails")
    if isinstance(thumbnails, list) and thumbnails:
        last_thumb = thumbnails[-1]
        if isinstance(last_thumb, dict) and last_thumb.get("url"):
            return last_thumb["url"]
    if entry.get("thumbnail"):
        return entry["thumbnail"]
    return DEFAULT_PLACEHOLDER_THUMB


def _normalize_playlist_tracks(
    entries: list[dict[str, Any]],
    source_url: str,
    parent_info: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Builds normalized track dictionaries from yt-dlp playlist entries."""
    tracks: list[dict[str, Any]] = []
    for entry in entries:
        v_url = _resolve_entry_url(entry, source_url, parent_info)
        if not v_url:
            continue
        tracks.append({
            "title": entry.get("title", "Unknown"),
            "url": v_url,
            "thumbnail": _extract_entry_thumbnail(entry),
            "duration": entry.get("duration"),
        })
    return tracks


class AudioService:
    """Manages audio extraction, caching, and stream resolution across platforms."""

    def __init__(self, max_cache_size: int = 500) -> None:
        """Initializes AudioService with an in-memory cache.

        Args:
            max_cache_size: Maximum entries in the audio info cache.
        """
        self._cache: dict[str, dict[str, Any]] = {}
        self._max_cache_size = max_cache_size

    def get_cached(self, url: str) -> dict[str, Any] | None:
        """Retrieves cached audio extraction info.

        Args:
            url: Audio resource URL.

        Returns:
            Dictionary with stream info or None if not cached.
        """
        return self._cache.get(url)

    def set_cached(self, url: str, info: dict[str, Any]) -> None:
        """Caches audio extraction info, pruning old items if capacity reached.

        Args:
            url: Audio resource URL.
            info: Dictionary containing audio_url, title, thumbnail, http_headers.
        """
        if len(self._cache) >= self._max_cache_size:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[url] = info

    def invalidate_cache(self, url: str) -> None:
        """Evicts a specific URL from the cache.

        Args:
            url: URL to remove from cache.
        """
        self._cache.pop(url, None)

    def _extract_ydl(self, target: str) -> dict[str, Any]:
        """Runs yt-dlp extraction synchronously in a worker thread.

        Args:
            target: URL or ytsearch query string.

        Returns:
            Dictionary with audio_url, title, thumbnail, and http_headers.
        """
        with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
            info = ydl.extract_info(target, download=False)
            if not isinstance(info, dict):
                raise ValueError("Không thể trích xuất thông tin âm thanh từ liên kết này.")
            if "entries" in info:
                entries = _materialize_entries(info.get("entries"))
                if not entries:
                    raise ValueError("Không tìm thấy bản ghi âm thanh phù hợp.")
                info = entries[0]

            return _build_stream_payload(info)

    async def extract_audio_info(self, url: str, force_refresh: bool = False) -> dict[str, Any]:
        """Extracts audio info for any supported platform (YouTube, Spotify, SoundCloud, Bandcamp, Direct).

        Args:
            url: Music URL to resolve.
            force_refresh: When True, bypasses cache and re-extracts fresh stream URL.

        Returns:
            Dictionary with audio stream info.

        Raises:
            ValueError: If URL cannot be resolved.
            yt_dlp.utils.DownloadError: If download fails.
        """
        url = validate_public_http_url(url)

        if not force_refresh:
            cached = self.get_cached(url)
            if cached:
                return cached

        if DIRECT_AUDIO_REGEX.search(url):
            filename = url.split("/")[-1].split("?")[0]
            info = {
                "audio_url": url,
                "title": filename,
                "thumbnail": "https://via.placeholder.com/150?text=Audio",
                "http_headers": {},
                "duration": None,
            }
            self.set_cached(url, info)
            return info

        if is_spotify_url(url):
            canonical_url = await spotify_service.resolve_canonical_url(url)
            parsed = parse_spotify_url_type_and_id(canonical_url)
            if not parsed:
                raise ValueError("Liên kết Spotify này không phải bài hát, album hoặc playlist được hỗ trợ.")
            if parsed[0] != "track":
                raise ValueError("Liên kết Spotify này là album hoặc playlist, không phải bài hát đơn lẻ.")

            meta = await spotify_service.get_track_metadata(canonical_url)
            search_query = f"ytsearch1:{meta.title} audio"
            logger.info("Resolving Spotify track '%s' via '%s'", meta.title, search_query)
            stream_info = await asyncio.to_thread(self._extract_ydl, search_query)
            stream_info["title"] = meta.title
            if meta.thumbnail:
                stream_info["thumbnail"] = meta.thumbnail
            self.set_cached(url, stream_info)
            if canonical_url != url:
                self.set_cached(canonical_url, stream_info)
            return stream_info

        info = await asyncio.to_thread(self._extract_ydl, url)
        self.set_cached(url, info)
        return info

    def _extract_ydl_playlist(self, url: str) -> list[dict[str, Any]]:
        """Extracts tracks from a YouTube, SoundCloud, or Bandcamp playlist.

        Args:
            url: Playlist URL.

        Returns:
            List of track dicts with title, url, thumbnail, duration.
        """
        with yt_dlp.YoutubeDL(YDL_PLAYLIST_OPTS) as ydl:
            info = ydl.extract_info(url, download=False)
            if not isinstance(info, dict):
                return []
            entries = _materialize_entries(info.get("entries"))
            return _normalize_playlist_tracks(entries, url, info)

    def _extract_flat_info(self, url: str) -> dict[str, Any]:
        """Extracts metadata for a URL, staying flat inside playlists.

        Args:
            url: Target URL.

        Returns:
            yt-dlp info dictionary with top-level metadata or entries.
        """
        with yt_dlp.YoutubeDL(YDL_PLAYLIST_OPTS) as ydl:
            info = ydl.extract_info(url, download=False)
            if not isinstance(info, dict):
                raise ValueError("Không thể phân tích thông tin từ liên kết này.")
            return info

    async def extract_playlist_info(self, url: str) -> PlaylistResponse:
        """Extracts tracklist from a playlist or album URL.

        Supports YouTube playlists, Spotify albums/playlists, SoundCloud sets, and Bandcamp albums.

        Args:
            url: Playlist URL.

        Returns:
            PlaylistResponse with extracted tracks.

        Raises:
            ValueError: If URL cannot be extracted.
        """
        url = validate_public_http_url(url)

        if is_spotify_url(url):
            canonical_url = await spotify_service.resolve_canonical_url(url)
            return await spotify_service.get_playlist_or_album(canonical_url)

        tracks_raw = await asyncio.to_thread(self._extract_ydl_playlist, url)
        if not tracks_raw:
            raise ValueError("Playlist trống hoặc không tìm thấy bài hát nào.")

        tracks = [
            AudioTrack(
                title=t["title"],
                url=t["url"],
                thumbnail=t["thumbnail"],
                duration=t.get("duration"),
            )
            for t in tracks_raw
        ]

        return PlaylistResponse(
            status="success",
            playlist_title="Playlist",
            thumbnail=tracks[0].thumbnail if tracks else None,
            tracks=tracks,
        )

    async def resolve_url(self, url: str) -> dict[str, Any]:
        """Categorizes and resolves any music URL into either track or playlist.

        Args:
            url: Target URL.

        Returns:
            Dictionary matching ResolveResponse fields.
        """
        url = validate_public_http_url(url)

        if DIRECT_AUDIO_REGEX.search(url):
            info = await self.extract_audio_info(url)
            stream_url = f"/api/stream?url={quote(url, safe='')}"
            return {
                "status": "success",
                "type": "track",
                "title": info["title"],
                "audio_url": stream_url,
                "thumbnail": info["thumbnail"],
                "duration": info.get("duration"),
            }

        if is_spotify_url(url):
            canonical_url = await spotify_service.resolve_canonical_url(url)
            parsed = parse_spotify_url_type_and_id(canonical_url)
            if not parsed:
                raise ValueError("Liên kết Spotify này không phải bài hát, album hoặc playlist được hỗ trợ.")
            if parsed[0] in ("album", "playlist"):
                playlist = await spotify_service.get_playlist_or_album(canonical_url)
                return {
                    "status": "success",
                    "type": "playlist",
                    "title": playlist.playlist_title,
                    "thumbnail": playlist.thumbnail,
                    "tracks": [t.model_dump() for t in playlist.tracks],
                }
            info = await self.extract_audio_info(canonical_url)
            stream_url = f"/api/stream?url={quote(canonical_url, safe='')}"
            return {
                "status": "success",
                "type": "track",
                "title": info["title"],
                "audio_url": stream_url,
                "thumbnail": info["thumbnail"],
                "duration": info.get("duration"),
            }

        flat_info = await asyncio.to_thread(self._extract_flat_info, url)
        entries = _materialize_entries(flat_info.get("entries"))

        if len(entries) > 1:
            tracks = _normalize_playlist_tracks(entries, url, flat_info)
            if not tracks:
                raise ValueError("Playlist trống hoặc không có liên kết bài hát hợp lệ.")

            cover = None
            if flat_info.get("thumbnails"):
                cover = flat_info["thumbnails"][-1].get("url")
            elif flat_info.get("thumbnail"):
                cover = flat_info["thumbnail"]
            if not cover and tracks:
                cover = tracks[0]["thumbnail"]

            return {
                "status": "success",
                "type": "playlist",
                "title": flat_info.get("title") or "Album / Playlist",
                "thumbnail": cover,
                "tracks": tracks,
            }

        target_url = url
        if len(entries) == 1:
            resolved_single = _resolve_entry_url(entries[0], url, flat_info)
            if resolved_single:
                target_url = validate_public_http_url(resolved_single)
            info = await self.extract_audio_info(target_url)
        elif _extract_stream_url(flat_info):
            info = _build_stream_payload(flat_info)
            self.set_cached(target_url, info)
        else:
            info = await self.extract_audio_info(target_url)

        stream_url = f"/api/stream?url={quote(target_url, safe='')}"
        return {
            "status": "success",
            "type": "track",
            "title": info["title"],
            "audio_url": stream_url,
            "thumbnail": info["thumbnail"],
            "duration": info.get("duration"),
        }


audio_service = AudioService()

