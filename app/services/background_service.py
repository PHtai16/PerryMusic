"""Service for managing custom user backgrounds."""

from pathlib import Path
import asyncio
import json

from app.core.logging import logger
from app.models.background import BackgroundInfo, BackgroundMetadata

MAX_BACKGROUND_SIZE_BYTES: int = 30 * 1024 * 1024
ALLOWED_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".gif"}


def detect_image_mime(header: bytes) -> str | None:
    """Identifies the actual MIME type of an image using magic byte headers.

    Args:
        header: Leading bytes of the file (at least 16 bytes).

    Returns:
        MIME type string or None if unidentifiable.
    """
    match header:
        case _ if header.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        case _ if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        case _ if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
            return "image/gif"
        case _:
            return None


def validate_image_payload(filename: str, content: bytes) -> str:
    """Validates uploaded image content for size, extension, and binary signature.

    Args:
        filename: Name of the uploaded file.
        content: Binary bytes of the image file.

    Returns:
        Verified MIME type.

    Raises:
        ValueError: If file is empty, oversized, invalid extension, or spoofed.
    """
    if not content:
        raise ValueError("Tệp tải lên rỗng.")

    if len(content) > MAX_BACKGROUND_SIZE_BYTES:
        max_mb = MAX_BACKGROUND_SIZE_BYTES // (1024 * 1024)
        raise ValueError(f"Dung lượng tệp vượt quá giới hạn cho phép ({max_mb}MB).")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Định dạng tệp không được hỗ trợ. Chỉ chấp nhận JPEG, JPG, PNG và GIF.")

    detected_mime = detect_image_mime(content[:16])
    if detected_mime is None:
        raise ValueError("Tệp không phải là ảnh hợp lệ hoặc dữ liệu bị lỗi.")

    match ext:
        case ".jpg" | ".jpeg" if detected_mime != "image/jpeg":
            raise ValueError("Nội dung tệp không khớp với phần mở rộng JPEG/JPG.")
        case ".png" if detected_mime != "image/png":
            raise ValueError("Nội dung tệp không khớp với phần mở rộng PNG.")
        case ".gif" if detected_mime != "image/gif":
            raise ValueError("Nội dung tệp không khớp với phần mở rộng GIF.")
        case _:
            pass

    return detected_mime


class BackgroundService:
    """Manages storage, retrieval, and deletion of custom wallpapers."""

    def __init__(self, storage_dir: Path | str = "uploads/background") -> None:
        """Initializes the background service with specified storage path.

        Args:
            storage_dir: Directory path where background files are preserved.
        """
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_file = self.storage_dir / "metadata.json"

    def _sync_write(
        self,
        target_path: Path,
        content: bytes,
        metadata: BackgroundMetadata,
    ) -> None:
        """Synchronously removes older files and writes new background on disk.

        Args:
            target_path: Path of the target image file.
            content: Raw image bytes.
            metadata: Metadata model instance.
        """
        for item in self.storage_dir.glob("current_background.*"):
            try:
                item.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Không thể xóa tệp hình nền cũ %s: %s", item, exc)

        with target_path.open("wb") as file_handle:
            file_handle.write(content)

        with self.metadata_file.open("w", encoding="utf-8") as meta_handle:
            meta_handle.write(metadata.model_dump_json(indent=2))

    async def save_background(self, filename: str, content: bytes) -> BackgroundInfo:
        """Validates and stores a new background image.

        Args:
            filename: Original filename submitted by client.
            content: Image byte content.

        Returns:
            BackgroundInfo describing the newly saved background.
        """
        mime_type = validate_image_payload(filename, content)
        ext = Path(filename).suffix.lower()
        if ext == ".jpeg":
            ext = ".jpg"

        stored_filename = f"current_background{ext}"
        target_path = self.storage_dir / stored_filename

        metadata = BackgroundMetadata(
            original_filename=Path(filename).name,
            stored_filename=stored_filename,
            mime_type=mime_type,
            size_bytes=len(content),
            updated_at=asyncio.get_running_loop().time(),
        )

        await asyncio.to_thread(self._sync_write, target_path, content, metadata)
        logger.info(
            "Đã lưu hình nền mới: %s (kích thước=%d bytes)",
            stored_filename,
            len(content),
        )

        return BackgroundInfo(
            has_background=True,
            filename=metadata.original_filename,
            mime_type=mime_type,
            url="/api/background",
        )

    def get_current_background(self) -> tuple[Path, str] | None:
        """Retrieves path and MIME type of the current background if present.

        Returns:
            Tuple of (Path, MIME) or None if absent.
        """
        if not self.metadata_file.exists():
            return None

        try:
            with self.metadata_file.open("r", encoding="utf-8") as meta_handle:
                data = json.load(meta_handle)
            metadata = BackgroundMetadata.model_validate(data)
            storage_root = self.storage_dir.resolve()
            target_path = (self.storage_dir / Path(metadata.stored_filename).name).resolve()
            if target_path.parent != storage_root:
                logger.warning("Phát hiện đường dẫn hình nền ngoài thư mục lưu trữ: %s", target_path)
                return None
            if target_path.exists() and target_path.is_file():
                return target_path, metadata.mime_type
            return None
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            logger.warning("Không đọc được metadata hình nền: %s", exc)
            return None

    def get_background_info(self) -> BackgroundInfo:
        """Retrieves metadata overview of current wallpaper.

        Returns:
            BackgroundInfo indicating status and URL.
        """
        current = self.get_current_background()
        if current is None:
            return BackgroundInfo(has_background=False)

        try:
            with self.metadata_file.open("r", encoding="utf-8") as meta_handle:
                metadata = BackgroundMetadata.model_validate_json(meta_handle.read())
            return BackgroundInfo(
                has_background=True,
                filename=metadata.original_filename,
                mime_type=metadata.mime_type,
                url="/api/background",
            )
        except (OSError, ValueError) as exc:
            logger.warning("Lỗi trích xuất thông tin hình nền: %s", exc)
            return BackgroundInfo(has_background=False)

    def _sync_remove(self) -> bool:
        """Synchronously cleans background files and metadata.

        Returns:
            True if any file was removed, False otherwise.
        """
        removed = False
        for item in self.storage_dir.glob("current_background.*"):
            try:
                item.unlink(missing_ok=True)
                removed = True
            except OSError as exc:
                logger.warning("Không thể xóa tệp %s: %s", item, exc)

        if self.metadata_file.exists():
            try:
                self.metadata_file.unlink(missing_ok=True)
                removed = True
            except OSError as exc:
                logger.warning("Không thể xóa metadata file: %s", exc)

        return removed

    async def remove_background(self) -> bool:
        """Removes the active wallpaper and clears storage.

        Returns:
            True if removed successfully, False if nothing existed.
        """
        result = await asyncio.to_thread(self._sync_remove)
        logger.info("Thao tác xóa hình nền hoàn tất, kết quả=%s", result)
        return result
