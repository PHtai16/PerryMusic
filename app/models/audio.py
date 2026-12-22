"""Pydantic models for music tracks, playlists, and streaming."""

from pydantic import BaseModel, Field


class AudioTrack(BaseModel):
    """Represents an individual audio track."""

    title: str = Field(..., description="Track title")
    url: str = Field(..., description="Original or resolved playable URL")
    thumbnail: str = Field(
        default="https://via.placeholder.com/150?text=Trống",
        description="Thumbnail image URL",
    )
    artist: str | None = Field(default=None, description="Artist name if available")
    duration: float | None = Field(default=None, description="Duration in seconds")


class AudioResponse(BaseModel):
    """Response model for /api/get_audio."""

    status: str = Field(default="success", description="Status string: success or error")
    title: str = Field(..., description="Track title")
    audio_url: str = Field(..., description="Proxy streaming URL")
    thumbnail: str = Field(..., description="Cover art URL")
    artist: str | None = Field(default=None, description="Artist name")
    duration: float | None = Field(default=None, description="Duration in seconds")
    message: str | None = Field(default=None, description="Error message if failed")


class PlaylistResponse(BaseModel):
    """Response model for /api/get_playlist."""

    status: str = Field(default="success", description="Status string: success or error")
    playlist_title: str = Field(default="Playlist", description="Title of the playlist/album")
    thumbnail: str | None = Field(default=None, description="Album or playlist cover art")
    tracks: list[AudioTrack] = Field(default_factory=list, description="List of playlist tracks")
    message: str | None = Field(default=None, description="Error message if failed")


class ResolveResponse(BaseModel):
    """Response model for /api/resolve."""

    status: str = Field(default="success", description="Status string: success or error")
    type: str = Field(..., description="Entity type: track or playlist")
    title: str = Field(default="", description="Track or playlist title")
    audio_url: str | None = Field(default=None, description="Proxy streaming URL if single track")
    thumbnail: str | None = Field(default=None, description="Cover art URL")
    artist: str | None = Field(default=None, description="Artist name if available")
    duration: float | None = Field(default=None, description="Duration in seconds if available")
    tracks: list[AudioTrack] = Field(default_factory=list, description="List of playlist tracks if playlist")
    message: str | None = Field(default=None, description="Error message if failed")

