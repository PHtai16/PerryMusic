"""API routes for audio track extraction, playlist expansion, and proxy streaming."""

from urllib.parse import quote
from typing import AsyncGenerator

import httpx
import yt_dlp
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from app.core.logging import logger
from app.models.audio import AudioResponse, PlaylistResponse, ResolveResponse
from app.services.audio_service import audio_service

router = APIRouter(prefix="/api")

STREAM_CLIENT_TIMEOUT = httpx.Timeout(connect=10.0, read=None, write=10.0, pool=10.0)


@router.get("/resolve", response_model=ResolveResponse)
async def resolve_url(url: str) -> JSONResponse:
    """Intelligently detects whether URL is a single track or album/playlist and resolves it.

    Args:
        url: Target audio or playlist URL.

    Returns:
        JSONResponse containing ResolveResponse payload.
    """
    try:
        result = await audio_service.resolve_url(url)
        return JSONResponse(result)
    except (yt_dlp.utils.DownloadError, ValueError) as exc:
        logger.error("Lỗi resolve url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "type": "error", "message": f"Không thể nhận diện liên kết: {exc}"},
            status_code=400,
        )
    except Exception as exc:
        logger.exception("Lỗi bất ngờ khi resolve url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "type": "error", "message": f"Lỗi nhận diện liên kết: {exc}"},
            status_code=500,
        )



@router.get("/get_audio", response_model=AudioResponse)
async def get_audio(url: str) -> JSONResponse:
    """Extracts song metadata and returns a proxy stream URL.

    Supports YouTube, Spotify, SoundCloud, Bandcamp, and direct media files.

    Args:
        url: Target audio track URL.

    Returns:
        JSONResponse with title, proxy audio_url, and thumbnail.
    """
    try:
        info = await audio_service.extract_audio_info(url)
        stream_url = f"/api/stream?url={quote(url, safe='')}"

        return JSONResponse({
            "status": "success",
            "title": info["title"],
            "audio_url": stream_url,
            "thumbnail": info["thumbnail"],
            "duration": info.get("duration"),
        })
    except (yt_dlp.utils.DownloadError, ValueError) as exc:
        logger.error("Lỗi trích xuất audio url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": f"Không thể lấy nhạc: {exc}"},
            status_code=400,
        )
    except KeyError as exc:
        logger.error("Thiếu trường dữ liệu trong audio info url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": f"Thiếu trường dữ liệu: {exc}"},
            status_code=500,
        )


@router.get("/get_playlist", response_model=PlaylistResponse)
async def get_playlist(url: str) -> JSONResponse:
    """Extracts playlist/album tracks from YouTube, Spotify, SoundCloud, or Bandcamp.

    Args:
        url: Playlist or album URL.

    Returns:
        JSONResponse with list of tracks.
    """
    try:
        result: PlaylistResponse = await audio_service.extract_playlist_info(url)
        return JSONResponse(result.model_dump())
    except (yt_dlp.utils.DownloadError, ValueError) as exc:
        logger.error("Lỗi trích xuất playlist url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": str(exc)},
            status_code=400,
        )
    except Exception as exc:
        logger.exception("Lỗi bất ngờ khi xử lý playlist url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": f"Lỗi xử lý playlist: {exc}"},
            status_code=500,
        )


@router.get("/stream")
async def stream_audio(url: str, request: Request) -> Response:
    """Proxies audio stream to browser, handling CORS, Range seeking, and auto-refresh on 403.

    Args:
        url: Original target audio URL.
        request: FastAPI Request containing optional Range header.

    Returns:
        StreamingResponse with audio data or error JSONResponse.
    """
    try:
        info = audio_service.get_cached(url)
        if not info:
            info = await audio_service.extract_audio_info(url)

        upstream_url = info["audio_url"]

        # Forward full upstream headers from yt-dlp
        upstream_headers: dict[str, str] = {}
        for k, v in info.get("http_headers", {}).items():
            if k.lower() != "host":
                upstream_headers[k] = v

        range_header = request.headers.get("range")
        if range_header:
            upstream_headers["Range"] = range_header

        client = httpx.AsyncClient(timeout=STREAM_CLIENT_TIMEOUT, follow_redirects=True)
        upstream_req = client.build_request("GET", upstream_url, headers=upstream_headers)
        response = await client.send(upstream_req, stream=True)

        # Handle expired playback links by auto-refreshing once
        if response.status_code in (403, 410):
            logger.warning("Upstream URL trả HTTP %s, đang tự động nạp luồng mới cho url=%s", response.status_code, url)
            await response.aclose()
            audio_service.invalidate_cache(url)
            info = await audio_service.extract_audio_info(url, force_refresh=True)
            upstream_url = info["audio_url"]
            upstream_headers.clear()
            for k, v in info.get("http_headers", {}).items():
                if k.lower() != "host":
                    upstream_headers[k] = v
            if range_header:
                upstream_headers["Range"] = range_header

            upstream_req = client.build_request("GET", upstream_url, headers=upstream_headers)
            response = await client.send(upstream_req, stream=True)

        upstream_ext = str(info.get("ext", "")).lower()
        upstream_ct = response.headers.get("content-type", "")

        if "audio/" in upstream_ct or "video/" in upstream_ct:
            content_type = upstream_ct
        elif upstream_ext in ("mp3", "mpeg"):
            content_type = "audio/mpeg"
        elif upstream_ext in ("m4a", "mp4", "aac"):
            content_type = "audio/mp4"
        elif upstream_ext in ("ogg", "opus"):
            content_type = "audio/ogg"
        elif upstream_ext in ("flac",):
            content_type = "audio/flac"
        elif upstream_ext in ("wav",):
            content_type = "audio/wav"
        else:
            content_type = "audio/webm"

        async def _generate_chunks() -> AsyncGenerator[bytes, None]:
            try:
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    yield chunk
            except (httpx.ReadError, httpx.RemoteProtocolError):
                logger.debug("Stream ngắt kết nối client cho url=%s", url)
            finally:
                await response.aclose()
                await client.aclose()

        resp_headers: dict[str, str] = {"accept-ranges": "bytes"}
        if "content-length" in response.headers:
            resp_headers["content-length"] = response.headers["content-length"]
        if "content-range" in response.headers:
            resp_headers["content-range"] = response.headers["content-range"]

        stream_status = response.status_code
        if range_header and stream_status == 200 and "content-range" in resp_headers:
            stream_status = 206

        return StreamingResponse(
            _generate_chunks(),
            status_code=stream_status,
            media_type=content_type,
            headers=resp_headers,
        )

    except httpx.HTTPStatusError as exc:
        logger.error("Upstream trả mã lỗi HTTP %s cho url=%s", exc.response.status_code, url)
        return JSONResponse(
            {"status": "error", "message": f"Máy chủ nguồn báo lỗi HTTP {exc.response.status_code}"},
            status_code=502,
        )
    except (httpx.TimeoutException, httpx.ConnectError) as exc:
        logger.error("Không thể kết nối upstream cho url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": "Không thể kết nối đến máy chủ phát nhạc"},
            status_code=502,
        )
    except Exception as exc:
        logger.exception("Lỗi proxy stream url=%s: %s", url, exc)
        return JSONResponse(
            {"status": "error", "message": f"Lỗi truyền tải luồng âm thanh: {exc}"},
            status_code=500,
        )
