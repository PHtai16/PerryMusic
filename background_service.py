"""Backward compatibility bridge for BackgroundService and related models."""

from app.models.background import (
    BackgroundActionResponse,
    BackgroundInfo,
    BackgroundMetadata,
)
from app.services.background_service import (
    ALLOWED_EXTENSIONS,
    MAX_BACKGROUND_SIZE_BYTES,
    BackgroundService,
    detect_image_mime,
    validate_image_payload,
)

__all__ = [
    "ALLOWED_EXTENSIONS",
    "MAX_BACKGROUND_SIZE_BYTES",
    "BackgroundActionResponse",
    "BackgroundInfo",
    "BackgroundMetadata",
    "BackgroundService",
    "detect_image_mime",
    "validate_image_payload",
]
