"""Pydantic models for custom wallpaper management."""

from pydantic import BaseModel, Field


class BackgroundMetadata(BaseModel):
    """Stores detailed file attributes for wallpaper files stored on disk."""

    original_filename: str = Field(..., description="Original filename uploaded by the user")
    stored_filename: str = Field(..., description="Actual filename stored on disk")
    mime_type: str = Field(..., description="Validated MIME type of the image")
    size_bytes: int = Field(..., ge=0, description="File size in bytes")
    updated_at: float = Field(..., description="Last update timestamp (Unix epoch)")


class BackgroundInfo(BaseModel):
    """Client-facing wallpaper state response model."""

    has_background: bool = Field(default=False, description="Whether custom background is set")
    filename: str | None = Field(default=None, description="Display name of background image")
    mime_type: str | None = Field(default=None, description="MIME type of background image")
    url: str | None = Field(default=None, description="API URL endpoint to download background")


class BackgroundActionResponse(BaseModel):
    """Standardized response model for background operations."""

    status: str = Field(..., description="Operation status: 'success' or 'error'")
    message: str = Field(..., description="Descriptive status message")
    data: BackgroundInfo | None = Field(default=None, description="Wallpaper state payload")
