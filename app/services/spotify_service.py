"""Spotify metadata scraper and resolver service."""

from urllib.parse import urlparse
import json
import re

import httpx

from app.core.logging import logger
from app.core.security import validate_public_http_url
from app.models.audio import AudioTrack, PlaylistResponse

SPOTIFY_DOMAINS: set[str] = {"open.spotify.com", "spotify.link", "spotify.com"}


def is_spotify_url(url: str) -> bool:
    """Checks whether the given URL is a Spotify link.

    Args:
        url: The candidate URL string.

    Returns:
        bool: True if URL matches Spotify domains.
    """
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        return host in SPOTIFY_DOMAINS or host.endswith(".spotify.com")
    except ValueError:
        return False


def parse_spotify_url_type_and_id(url: str) -> tuple[str, str] | None:
    """Extracts entity type (track, album, playlist) and ID from a Spotify URL.

    Args:
        url: Spotify link.

    Returns:
        Tuple of (type, id) or None if pattern does not match.
    """
    parsed = urlparse(url)
    match = re.search(r"/(track|album|playlist)/([a-zA-Z0-9]+)", parsed.path)
    if match:
        return match.group(1), match.group(2)
    return None


class SpotifyService:
    """Extracts track and playlist metadata from Spotify public endpoints."""

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        """Initializes SpotifyService with configurable timeout.

        Args:
            timeout_seconds: Request timeout in seconds.
        """
        self.timeout = timeout_seconds

    async def _fetch_embed_html(self, entity_type: str, entity_id: str) -> str:
        """Fetches the embed page HTML for the Spotify resource.

        Args:
            entity_type: Entity type (track, album, playlist).
            entity_id: Base62 entity ID.

        Returns:
            HTML string content.

        Raises:
            httpx.HTTPError: If network or HTTP status failure occurs.
        """
        embed_url = f"https://open.spotify.com/embed/{entity_type}/{entity_id}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(embed_url, headers=headers)
            resp.raise_for_status()
            return resp.text

    def _extract_next_data(self, html: str) -> dict:
        """Parses __NEXT_DATA__ JSON blob from the embed HTML.

        Args:
            html: HTML text from Spotify embed.

        Returns:
            Parsed JSON dict.

        Raises:
            ValueError: If __NEXT_DATA__ cannot be located or parsed.
        """
        start = html.find('{"props"')
        if start == -1:
            raise ValueError("Không tìm thấy dữ liệu __NEXT_DATA__ trên Spotify embed.")
        end = html.find("</script>", start)
        if end == -1:
            raise ValueError("Cấu trúc thẻ script Spotify embed không hợp lệ.")

        json_str = html[start:end]
        return json.loads(json_str)

    async def get_track_metadata(self, url: str) -> AudioTrack:
        """Retrieves metadata for a single Spotify track.

        Args:
            url: Spotify track URL.

        Returns:
            AudioTrack model with title, artist, and cover art.

        Raises:
            ValueError: If URL is invalid or metadata extraction fails.
        """
        url = validate_public_http_url(url)
        parsed = parse_spotify_url_type_and_id(url)
        if not parsed or parsed[0] != "track":
            raise ValueError("URL không phải là một Spotify track hợp lệ.")

        entity_type, entity_id = parsed
        html = await self._fetch_embed_html(entity_type, entity_id)
        data = self._extract_next_data(html)

        entity = data["props"]["pageProps"]["state"]["data"]["entity"]
        title = entity.get("title") or entity.get("name", "Unknown Track")

        artists = entity.get("artists", [])
        artist_name = artists[0].get("name", "") if artists else ""
        if artist_name:
            full_title = f"{artist_name} - {title}"
        else:
            full_title = title

        images = entity.get("visualIdentity", {}).get("image", [])
        thumbnail = images[0].get("url") if images else "https://via.placeholder.com/150?text=Spotify"
        duration_ms = entity.get("duration", 0)
        duration_sec = duration_ms / 1000.0 if duration_ms else None

        return AudioTrack(
            title=full_title,
            url=url,
            thumbnail=thumbnail,
            artist=artist_name or None,
            duration=duration_sec,
        )

    async def get_playlist_or_album(self, url: str) -> PlaylistResponse:
        """Retrieves tracks from a Spotify album or playlist.

        Args:
            url: Spotify album or playlist URL.

        Returns:
            PlaylistResponse with list of tracks.

        Raises:
            ValueError: If extraction or parsing fails.
        """
        url = validate_public_http_url(url)
        parsed = parse_spotify_url_type_and_id(url)
        if not parsed or parsed[0] not in ("album", "playlist"):
            raise ValueError("URL không phải là một Spotify album hoặc playlist hợp lệ.")

        entity_type, entity_id = parsed
        html = await self._fetch_embed_html(entity_type, entity_id)
        data = self._extract_next_data(html)

        entity = data["props"]["pageProps"]["state"]["data"]["entity"]
        playlist_title = entity.get("name", "Spotify Collection")
        images = entity.get("visualIdentity", {}).get("image", [])
        cover_thumbnail = images[0].get("url") if images else "https://via.placeholder.com/150?text=Spotify"

        track_list_raw = entity.get("trackList", [])
        tracks: list[AudioTrack] = []

        for item in track_list_raw:
            t_title = item.get("title", "Unknown")
            t_artist = item.get("subtitle", "")
            t_uri = item.get("uri", "")
            t_url = f"https://open.spotify.com/track/{t_uri.split(':')[-1]}" if t_uri else url
            display_title = f"{t_artist} - {t_title}" if t_artist else t_title
            dur_ms = item.get("duration", 0)

            tracks.append(
                AudioTrack(
                    title=display_title,
                    url=t_url,
                    thumbnail=cover_thumbnail,
                    artist=t_artist or None,
                    duration=(dur_ms / 1000.0) if dur_ms else None,
                )
            )

        logger.info(
            "Đã trích xuất Spotify %s: '%s' với %d bài hát",
            entity_type,
            playlist_title,
            len(tracks),
        )

        return PlaylistResponse(
            status="success",
            playlist_title=playlist_title,
            thumbnail=cover_thumbnail,
            tracks=tracks,
        )


spotify_service = SpotifyService()
