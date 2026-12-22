"""Bộ kiểm thử đơn vị cho dịch vụ quản lý hình nền."""

from pathlib import Path
import pytest

from background_service import (
    BackgroundService,
    detect_image_mime,
    validate_image_payload,
    MAX_BACKGROUND_SIZE_BYTES,
)

# Header mẫu cho các định dạng ảnh hợp lệ
SAMPLE_JPEG_BYTES: bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 32
SAMPLE_PNG_BYTES: bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 32
SAMPLE_GIF87A_BYTES: bytes = b"GIF87a\x01\x00\x01\x00\x80\x00\x00" + b"\x00" * 32
SAMPLE_GIF89A_BYTES: bytes = b"GIF89a\x01\x00\x01\x00\x80\x00\x00" + b"\x00" * 32


@pytest.fixture
def temp_background_service(tmp_path: Path) -> BackgroundService:
    """Fixture tạo thực thể BackgroundService sử dụng thư mục tạm."""
    return BackgroundService(storage_dir=tmp_path / "test_backgrounds")


def test_detect_image_mime_valid_formats() -> None:
    """Kiểm tra nhận diện đúng MIME type cho các header ảnh hợp lệ."""
    assert detect_image_mime(SAMPLE_JPEG_BYTES) == "image/jpeg"
    assert detect_image_mime(SAMPLE_PNG_BYTES) == "image/png"
    assert detect_image_mime(SAMPLE_GIF87A_BYTES) == "image/gif"
    assert detect_image_mime(SAMPLE_GIF89A_BYTES) == "image/gif"


def test_detect_image_mime_invalid() -> None:
    """Kiểm tra trả về None đối với dữ liệu không phải ảnh."""
    assert detect_image_mime(b"<!DOCTYPE html>") is None
    assert detect_image_mime(b"MZ\x90\x00") is None
    assert detect_image_mime(b"") is None


def test_validate_image_payload_success() -> None:
    """Kiểm tra xác thực thành công các tệp ảnh hợp lệ."""
    assert validate_image_payload("photo.jpg", SAMPLE_JPEG_BYTES) == "image/jpeg"
    assert validate_image_payload("photo.jpeg", SAMPLE_JPEG_BYTES) == "image/jpeg"
    assert validate_image_payload("graphic.png", SAMPLE_PNG_BYTES) == "image/png"
    assert validate_image_payload("animation.gif", SAMPLE_GIF89A_BYTES) == "image/gif"


def test_validate_image_payload_empty_content() -> None:
    """Kiểm tra ném ngoại lệ khi nội dung tệp rỗng."""
    with pytest.raises(ValueError, match="rỗng"):
        validate_image_payload("empty.jpg", b"")


def test_validate_image_payload_oversized() -> None:
    """Kiểm tra ném ngoại lệ khi dung lượng tệp vượt ngưỡng tối đa."""
    huge_content = SAMPLE_JPEG_BYTES + b"\x00" * (MAX_BACKGROUND_SIZE_BYTES + 10)
    with pytest.raises(ValueError, match="vượt quá giới hạn"):
        validate_image_payload("huge.jpg", huge_content)


def test_validate_image_payload_unsupported_extension() -> None:
    """Kiểm tra từ chối các định dạng tệp không nằm trong danh mục cho phép."""
    with pytest.raises(ValueError, match="không được hỗ trợ"):
        validate_image_payload("script.exe", SAMPLE_JPEG_BYTES)

    with pytest.raises(ValueError, match="không được hỗ trợ"):
        validate_image_payload("image.bmp", b"BM" + b"\x00" * 32)


def test_validate_image_payload_mismatched_content() -> None:
    """Kiểm tra phát hiện tệp giả mạo phần mở rộng."""
    # Đặt đuôi .jpg nhưng nội dung thực tế là PNG
    with pytest.raises(ValueError, match="không khớp"):
        validate_image_payload("fake.jpg", SAMPLE_PNG_BYTES)

    # Đặt đuôi .png nhưng nội dung thực tế là GIF
    with pytest.raises(ValueError, match="không khớp"):
        validate_image_payload("fake.png", SAMPLE_GIF89A_BYTES)


@pytest.mark.asyncio
async def test_save_and_retrieve_background(temp_background_service: BackgroundService) -> None:
    """Kiểm tra quy trình lưu trữ và đọc lại hình nền tùy chỉnh."""
    info = await temp_background_service.save_background("custom.png", SAMPLE_PNG_BYTES)

    assert info.has_background is True
    assert info.filename == "custom.png"
    assert info.mime_type == "image/png"
    assert info.url == "/api/background"

    current = temp_background_service.get_current_background()
    assert current is not None
    path, mime = current
    assert path.exists()
    assert mime == "image/png"
    assert path.read_bytes() == SAMPLE_PNG_BYTES

    bg_info = temp_background_service.get_background_info()
    assert bg_info.has_background is True
    assert bg_info.filename == "custom.png"


@pytest.mark.asyncio
async def test_overwrite_background_replaces_old(temp_background_service: BackgroundService) -> None:
    """Kiểm tra khi tải ảnh mới thì ảnh cũ trước đó được dọn dẹp sạch sẽ."""
    # Bước 1: Lưu ảnh PNG
    await temp_background_service.save_background("first.png", SAMPLE_PNG_BYTES)
    first_path, _ = temp_background_service.get_current_background()
    assert first_path.name == "current_background.png"

    # Bước 2: Lưu đè ảnh GIF
    await temp_background_service.save_background("second.gif", SAMPLE_GIF89A_BYTES)
    second_path, mime = temp_background_service.get_current_background()
    assert second_path.name == "current_background.gif"
    assert mime == "image/gif"

    # Đảm bảo tệp PNG cũ đã bị gỡ bỏ, không để lại rác
    assert not first_path.exists()


@pytest.mark.asyncio
async def test_remove_background(temp_background_service: BackgroundService) -> None:
    """Kiểm tra tính năng xóa hình nền trở về trạng thái mặc định."""
    await temp_background_service.save_background("photo.jpg", SAMPLE_JPEG_BYTES)
    assert temp_background_service.get_background_info().has_background is True

    removed = await temp_background_service.remove_background()
    assert removed is True
    assert temp_background_service.get_background_info().has_background is False
    assert temp_background_service.get_current_background() is None
