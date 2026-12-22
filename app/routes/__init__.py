"""Routes package."""

from app.routes.audio import router as audio_router
from app.routes.background import router as background_router
from app.routes.pages import router as pages_router
from app.routes.sync import router as sync_router
from app.routes.system import router as system_router

__all__ = [
    "audio_router",
    "background_router",
    "pages_router",
    "sync_router",
    "system_router",
]
