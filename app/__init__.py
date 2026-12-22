"""Perry's Music Player FastAPI application initialization."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR
from app.core.logging import logger
from app.routes.audio import router as audio_router
from app.routes.background import router as background_router
from app.routes.pages import router as pages_router
from app.routes.sync import router as sync_router
from app.routes.system import router as system_router


def create_app() -> FastAPI:
    """Factory function to build and configure the FastAPI application.

    Returns:
        FastAPI: Configured web application instance.
    """
    application = FastAPI(
        title="Perry's Music Player",
        description="Portal music player supporting multi-source streaming and sleek iPod UI.",
        version="2.0.0",
    )

    # Mount static assets
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # Register modular routers
    application.include_router(pages_router)
    application.include_router(audio_router)
    application.include_router(background_router)
    application.include_router(system_router)
    application.include_router(sync_router)

    logger.info("Khởi tạo ứng dụng Perry's Music Player thành công.")
    return application


app = create_app()

__all__ = ["app", "create_app"]
