"""Perry's Music Player FastAPI application initialization."""

import asyncio
from contextlib import asynccontextmanager
import sys
from typing import Any, AsyncIterator, Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR
from app.core.logging import logger
from app.routes.audio import router as audio_router
from app.routes.background import router as background_router
from app.routes.pages import router as pages_router
from app.routes.sync import router as sync_router
from app.routes.system import router as system_router

CONTENT_SECURITY_POLICY: str = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: https:; "
    "media-src 'self' blob: https:; "
    "worker-src 'self' blob:; "
    "connect-src 'self' ws: wss:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)


def install_windows_loop_exception_handler(loop: asyncio.AbstractEventLoop | None = None) -> None:
    """Suppresses harmless WinError 10054 reset tracebacks on Windows ProactorEventLoop."""
    if sys.platform != "win32":
        return

    target_loop = loop or asyncio.get_running_loop()
    previous_handler = target_loop.get_exception_handler()

    def _handle_loop_exception(
        current_loop: asyncio.AbstractEventLoop,
        context: dict[str, Any],
    ) -> None:
        exc = context.get("exception")
        if isinstance(exc, ConnectionResetError) and getattr(exc, "winerror", None) == 10054:
            logger.debug("Bỏ qua lỗi ngắt socket client trên Windows (WinError 10054).")
            return
        if previous_handler is not None:
            previous_handler(current_loop, context)
        else:
            current_loop.default_exception_handler(context)

    target_loop.set_exception_handler(_handle_loop_exception)


@asynccontextmanager
async def _app_lifespan(_application: FastAPI) -> AsyncIterator[None]:
    """Configures runtime event loop guards during application startup."""
    install_windows_loop_exception_handler()
    yield


def create_app() -> FastAPI:
    """Factory function to build and configure the FastAPI application.

    Returns:
        FastAPI: Configured web application instance.
    """
    application = FastAPI(
        title="Perry's Music Player",
        description="Portal music player supporting multi-source streaming and sleek iPod UI.",
        version="2.0.0",
        lifespan=_app_lifespan,
    )

    @application.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Applies standard security response headers to every HTTP response."""
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(pages_router)
    application.include_router(audio_router)
    application.include_router(background_router)
    application.include_router(system_router)
    application.include_router(sync_router)

    logger.info("Khởi tạo ứng dụng Perry's Music Player thành công.")
    return application


app = create_app()

__all__ = ["app", "create_app", "install_windows_loop_exception_handler"]
