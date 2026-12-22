"""Kiểm thử tích hợp các endpoint API quản lý hình nền trong FastAPI."""

from io import BytesIO
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from background_service import BackgroundService
from main import app
import main

SAMPLE_PNG: bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 32
SAMPLE_GIF: bytes = b"GIF89a\x01\x00\x01\x00\x80\x00\x00" + b"\x00" * 32


@pytest.fixture(autouse=True)
def isolate_background_service(tmp_path: Path) -> None:
    """Fixture tự động chuyển hướng BackgroundService sang thư mục tạm trước mỗi test."""
    test_service = BackgroundService(storage_dir=tmp_path / "api_test_bg")
    main.background_service = test_service


def test_api_get_background_info_initial() -> None:
    """Kiểm tra API thông tin hình nền khi chưa có ảnh nào."""
    client = TestClient(app)
    response = client.get("/api/background/info")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["data"]["has_background"] is False


def test_api_get_background_not_found() -> None:
    """Kiểm tra API trả về 404 khi truy vấn hình nền chưa được cài đặt."""
    client = TestClient(app)
    response = client.get("/api/background")
    assert response.status_code == 404
    assert "error" in response.json()["status"]


def test_api_upload_and_retrieve_background() -> None:
    """Kiểm tra luồng tải ảnh lên và tải ảnh về qua API."""
    client = TestClient(app)

    # Tải lên tệp PNG
    upload_res = client.post(
        "/api/background",
        files={"file": ("test_bg.png", BytesIO(SAMPLE_PNG), "image/png")},
    )
    assert upload_res.status_code == 200
    res_data = upload_res.json()
    assert res_data["status"] == "success"
    assert res_data["data"]["mime_type"] == "image/png"

    # Kiểm tra lại thông tin
    info_res = client.get("/api/background/info")
    assert info_res.status_code == 200
    assert info_res.json()["data"]["has_background"] is True

    # Tải ảnh về
    get_res = client.get("/api/background")
    assert get_res.status_code == 200
    assert get_res.headers["content-type"] == "image/png"
    assert get_res.content == SAMPLE_PNG


def test_api_upload_gif_success() -> None:
    """Kiểm tra hỗ trợ tải lên ảnh GIF động thành công."""
    client = TestClient(app)
    upload_res = client.post(
        "/api/background",
        files={"file": ("animation.gif", BytesIO(SAMPLE_GIF), "image/gif")},
    )
    assert upload_res.status_code == 200
    assert upload_res.json()["data"]["mime_type"] == "image/gif"


def test_api_upload_invalid_file_rejected() -> None:
    """Kiểm tra từ chối tệp không hợp lệ với mã lỗi 400."""
    client = TestClient(app)
    upload_res = client.post(
        "/api/background",
        files={"file": ("bad_file.txt", BytesIO(b"hello world"), "text/plain")},
    )
    assert upload_res.status_code == 400
    assert upload_res.json()["status"] == "error"


def test_api_delete_background() -> None:
    """Kiểm tra xóa hình nền qua DELETE endpoint."""
    client = TestClient(app)

    # Tải ảnh trước
    client.post(
        "/api/background",
        files={"file": ("test.png", BytesIO(SAMPLE_PNG), "image/png")},
    )

    # Gọi xóa
    del_res = client.delete("/api/background")
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "success"

    # Xác nhận ảnh đã không còn
    info_res = client.get("/api/background/info")
    assert info_res.json()["data"]["has_background"] is False

    get_res = client.get("/api/background")
    assert get_res.status_code == 404
