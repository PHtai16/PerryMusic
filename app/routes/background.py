"""API routes for managing custom wallpaper uploads and queries."""

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app.config import BACKGROUND_DIR
from app.core.logging import logger
from app.models.background import BackgroundActionResponse, BackgroundInfo
from app.services.background_service import BackgroundService, MAX_BACKGROUND_SIZE_BYTES

router = APIRouter(prefix="/api/background")
background_service = BackgroundService(storage_dir=BACKGROUND_DIR)
UPLOAD_CHUNK_SIZE: int = 65536


async def _read_bounded_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Reads an uploaded file in bounded chunks to prevent memory exhaustion."""
    buffer = bytearray()
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise OverflowError("Dung lượng tệp vượt quá giới hạn cho phép.")
    return bytes(buffer)


@router.post("", response_model=BackgroundActionResponse)
async def upload_background(file: UploadFile = File(...)) -> JSONResponse:
    """Accepts and stores an uploaded background image (JPEG, PNG, GIF).

    Args:
        file: Multipart uploaded file object.

    Returns:
        JSONResponse with upload result status and image metadata.
    """
    try:
        content = await _read_bounded_upload(file, MAX_BACKGROUND_SIZE_BYTES)
        info = await background_service.save_background(
            filename=file.filename or "wallpaper.jpg",
            content=content,
        )
        return JSONResponse({
            "status": "success",
            "message": "Cập nhật hình nền thành công.",
            "data": info.model_dump(),
        })
    except OverflowError:
        max_mb = MAX_BACKGROUND_SIZE_BYTES // (1024 * 1024)
        logger.warning("Tệp hình nền vượt quá giới hạn %dMB.", max_mb)
        return JSONResponse(
            {"status": "error", "message": f"Dung lượng tệp vượt quá giới hạn cho phép ({max_mb}MB)."},
            status_code=413,
        )
    except ValueError as exc:
        logger.warning("Dữ liệu ảnh không hợp lệ: %s", exc)
        return JSONResponse(
            {"status": "error", "message": str(exc)},
            status_code=400,
        )
    except OSError as exc:
        logger.error("Lỗi I/O khi lưu hình nền: %s", exc)
        return JSONResponse(
            {"status": "error", "message": "Không thể ghi tệp hình nền vào đĩa."},
            status_code=500,
        )


@router.get("", response_model=None)
async def get_background_image() -> Response:
    """Streams the active wallpaper file with appropriate media type.

    Returns:
        FileResponse containing the image or 404 JSONResponse if not set.
    """
    current = background_service.get_current_background()
    if current is None:
        return JSONResponse(
            {"status": "error", "message": "Chưa có hình nền tùy chỉnh nào."},
            status_code=404,
        )

    file_path, mime_type = current
    return FileResponse(
        path=file_path,
        media_type=mime_type,
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/info", response_model=BackgroundActionResponse)
async def get_background_info() -> JSONResponse:
    """Retrieves current wallpaper configuration status.

    Returns:
        JSONResponse with BackgroundInfo payload.
    """
    info: BackgroundInfo = background_service.get_background_info()
    return JSONResponse({
        "status": "success",
        "data": info.model_dump(),
    })


@router.delete("", response_model=BackgroundActionResponse)
async def delete_background_image() -> JSONResponse:
    """Deletes the custom wallpaper and reverts to default background.

    Returns:
        JSONResponse indicating deletion outcome.
    """
    try:
        removed = await background_service.remove_background()
        message = "Đã xóa hình nền tùy chỉnh." if removed else "Không có hình nền tùy chỉnh nào để xóa."
        return JSONResponse({
            "status": "success",
            "message": message,
        })
    except OSError as exc:
        logger.error("Lỗi khi xóa tệp hình nền: %s", exc)
        return JSONResponse(
            {"status": "error", "message": "Không thể xóa tệp hình nền."},
            status_code=500,
        )
