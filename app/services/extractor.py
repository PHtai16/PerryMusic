import yt_dlp

from app.core.security import validate_public_http_url

YDL_OPTS: dict = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "skip_download": True,
    "remote_components": ["ejs:github"],
}

YDL_PLAYLIST_OPTS: dict = {
    "format": "bestaudio/best",
    "noplaylist": False,
    "quiet": True,
    "skip_download": True,
    "extract_flat": True,
    "remote_components": ["ejs:github"],
}

# In-memory cache for audio info (URL -> info dict)
_audio_cache: dict[str, dict] = {}

def get_cached_info(url: str) -> dict | None:
    """Retrieve extracted info from cache if available.
    
    Args:
        url: The URL to look up.
        
    Returns:
        The cached info dict, or None if not found.
    """
    return _audio_cache.get(url)

def cache_info(url: str, info: dict) -> None:
    """Save extracted info to cache.
    
    Args:
        url: The URL of the audio.
        info: The extracted info dict.
    """
    _audio_cache[url] = info

def extract_audio_info(url: str) -> dict:
    """Extract audio information from a URL using yt-dlp.

    Args:
        url: The URL to extract info for (YouTube, SoundCloud, Bandcamp, etc.).
        
    Returns:
        Dict containing audio_url, title, thumbnail, and http_headers.
        
    Raises:
        yt_dlp.utils.DownloadError: If yt-dlp fails to download info.
        KeyError: If expected fields are missing in the extracted info.
    """
    safe_url = validate_public_http_url(url)
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        info = ydl.extract_info(safe_url, download=False)
        return {
            "audio_url": info["url"],
            "title": info.get("title", "Unknown Title"),
            "thumbnail": info.get(
                "thumbnail", "https://via.placeholder.com/150?text=Trống"
            ),
            "http_headers": info.get("http_headers", {}),
        }

def extract_playlist_info(url: str) -> list[dict]:
    """Extract a list of tracks from a playlist URL using yt-dlp.

    Args:
        url: The playlist URL.
        
    Returns:
        List of dicts containing title, url, and thumbnail for each track.
        
    Raises:
        yt_dlp.utils.DownloadError: If yt-dlp fails to download info.
    """
    safe_url = validate_public_http_url(url)
    with yt_dlp.YoutubeDL(YDL_PLAYLIST_OPTS) as ydl:
        info = ydl.extract_info(safe_url, download=False)
        entries = info.get("entries", [])
        tracks: list[dict] = []
        for entry in entries:
            if entry is None:
                continue
            video_url = entry.get("url") or entry.get("id", "")
            if not video_url.startswith("http"):
                video_url = f"https://www.youtube.com/watch?v={video_url}"
            tracks.append({
                "title": entry.get("title", "Unknown"),
                "url": video_url,
                "thumbnail": entry.get("thumbnails", [{}])[-1].get(
                    "url", "https://via.placeholder.com/150?text=Trống"
                ) if entry.get("thumbnails") else (
                    entry.get("thumbnail", "https://via.placeholder.com/150?text=Trống")
                ),
            })
        return tracks
