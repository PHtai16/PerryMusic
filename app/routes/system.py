"""System lifecycle endpoints."""

import os
import threading

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.core.logging import logger
from app.core.security import is_local_client

router = APIRouter(prefix="/api")


@router.post("/shutdown")
async def shutdown_server(request: Request) -> JSONResponse:
    """Gracefully terminates the server when requested from the local machine."""
    client_host = request.client.host if request.client else None
    if not is_local_client(client_host):
        logger.warning("Từ chối yêu cầu tắt máy chủ từ địa chỉ ngoài cục bộ: %s", client_host)
        return JSONResponse(
            {"status": "error", "message": "Chỉ máy chủ cục bộ mới có quyền tắt hệ thống."},
            status_code=403,
        )

    def _exit() -> None:
        os._exit(0)

    threading.Timer(0.2, _exit).start()
    return JSONResponse({"status": "success", "message": "Server is shutting down"})
