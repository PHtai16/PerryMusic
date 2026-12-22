from typing import Any
from urllib.parse import quote
import asyncio
import re

import yt_dlp

from app.core.logging import logger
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


YDL_OPTS: dict[str, Any] = {
    "format": "bestaudio[protocol^=http]/bestaudio[ext=mp3]/bestaudio/best",
    "noplaylist": True,
    "playlist_items": "1",
    "quiet": True,
    "skip_download": True,
    "remote_components": ["ejs:github"],
    "socket_timeout": 10,
    "nocheckcertificate": True,
    "prefer_insecure": True,
    "geo_bypass": True,
    "logger": YtdlLogger(),
    "extractor_args": {
        "youtube": {
            "player_client": ["android", "web"],
        }
    },
}


YDL_PLAYLIST_OPTS: dict[str, Any] = {
    "format": "bestaudio/best",
    "noplaylist": False,
    "quiet": True,
    "skip_download": True,
    "extract_flat": True,
    "remote_components": ["ejs:github"],
    "socket_timeout": 10,
    "logger": YtdlLogger(),
}

DIRECT_AUDIO_REGEX = re.compile(r"\.(mp3|m4a|aac|flac|ogg|wav)(\?.*)?$", re.IGNORECASE)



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
            if "entries" in info and info["entries"]:
                info = info["entries"][0]

            return {
                "audio_url": info["url"],
                "title": info.get("title", "Unknown Title"),
                "thumbnail": info.get(
                    "thumbnail", "https://via.placeholder.com/150?text=Trống"
                ),
                "http_headers": info.get("http_headers", {}),
                "duration": info.get("duration"),
                "ext": info.get("ext"),
            }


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
        if not force_refresh:
            cached = self.get_cached(url)
            if cached:
                return cached

        # Case 1: Direct audio file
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

        # Case 2: Spotify track
        if is_spotify_url(url):
            parsed = parse_spotify_url_type_and_id(url)
            if parsed and parsed[0] == "track":
                meta = await spotify_service.get_track_metadata(url)
                search_query = f"ytsearch1:{meta.title} audio"
                logger.info("Resolving Spotify track '%s' via '%s'", meta.title, search_query)
                stream_info = await asyncio.to_thread(self._extract_ydl, search_query)
                stream_info["title"] = meta.title
                if meta.thumbnail:
                    stream_info["thumbnail"] = meta.thumbnail
                self.set_cached(url, stream_info)
                return stream_info

        # Case 3: Standard yt-dlp supported source (YouTube, SoundCloud, Bandcamp, Mixcloud, etc.)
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
            entries = info.get("entries", [])
            tracks: list[dict[str, Any]] = []
            for entry in entries:
                if entry is None:
                    continue
                v_url = entry.get("url") or entry.get("webpage_url") or entry.get("id", "")
                if not v_url.startswith("http"):
                    v_url = f"https://www.youtube.com/watch?v={v_url}"
                thumb = "https://via.placeholder.com/150?text=Trống"
                if entry.get("thumbnails"):
                    thumb = entry["thumbnails"][-1].get("url", thumb)
                elif entry.get("thumbnail"):
                    thumb = entry["thumbnail"]

                tracks.append({
                    "title": entry.get("title", "Unknown"),
                    "url": v_url,
                    "thumbnail": thumb,
                    "duration": entry.get("duration"),
                })
            return tracks

    def _extract_flat_info(self, url: str) -> dict[str, Any]:
        """Extracts flat metadata for a URL without downloading media streams.

        Args:
            url: Target URL.

        Returns:
            yt-dlp info dictionary with top-level entries.
        """
        with yt_dlp.YoutubeDL(YDL_PLAYLIST_OPTS) as ydl:
            return ydl.extract_info(url, download=False)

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
        if is_spotify_url(url):
            return await spotify_service.get_playlist_or_album(url)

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
        # Case 1: Direct media files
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

        # Case 2: Spotify
        if is_spotify_url(url):
            parsed = parse_spotify_url_type_and_id(url)
            if parsed and parsed[0] in ("album", "playlist"):
                playlist = await spotify_service.get_playlist_or_album(url)
                return {
                    "status": "success",
                    "type": "playlist",
                    "title": playlist.playlist_title,
                    "thumbnail": playlist.thumbnail,
                    "tracks": [t.model_dump() for t in playlist.tracks],
                }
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

        # Case 3: Other providers (YouTube, SoundCloud, Bandcamp, etc.)
        flat_info = await asyncio.to_thread(self._extract_flat_info, url)
        entries = flat_info.get("entries")

        if entries and len(entries) > 1:
            tracks: list[dict[str, Any]] = []
            for entry in entries:
                if entry is None:
                    continue
                v_url = entry.get("url") or entry.get("webpage_url") or entry.get("id", "")
                if not v_url.startswith("http"):
                    v_url = f"https://www.youtube.com/watch?v={v_url}"
                thumb = "https://via.placeholder.com/150?text=Trống"
                if entry.get("thumbnails"):
                    thumb = entry["thumbnails"][-1].get("url", thumb)
                elif entry.get("thumbnail"):
                    thumb = entry["thumbnail"]

                tracks.append({
                    "title": entry.get("title", "Unknown"),
                    "url": v_url,
                    "thumbnail": thumb,
                    "duration": entry.get("duration"),
                })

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
        if entries and len(entries) == 1:
            first = entries[0]
            if first:
                v_url = first.get("url") or first.get("webpage_url")
                if v_url and v_url.startswith("http"):
                    target_url = v_url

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

