"""System lifecycle endpoints."""

import os
from fastapi import APIRouter

router = APIRouter(prefix="/api")


@router.post("/shutdown")
async def shutdown_server() -> dict[str, str]:
    """Gracefully terminates the server when the user closes the browser."""
    # Delay exit slightly so HTTP response completes
    def _exit() -> None:
        os._exit(0)

    import threading
    threading.Timer(0.2, _exit).start()
    return {"status": "success", "message": "Server is shutting down"}
