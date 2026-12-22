"""Routes for HTML page rendering."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import TEMPLATES_DIR

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@router.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    """Renders the main Perry's Music Player interface.

    Args:
        request: FastAPI HTTP request.

    Returns:
        HTMLResponse rendering index.html.
    """
    response = templates.TemplateResponse(request=request, name="index.html")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@router.get("/remote", response_class=HTMLResponse)
async def remote_control(request: Request) -> HTMLResponse:
    """Renders the mobile-optimized remote controller interface.

    Args:
        request: FastAPI HTTP request.

    Returns:
        HTMLResponse rendering remote.html.
    """
    response = templates.TemplateResponse(request=request, name="remote.html")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@router.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    """Handles browser favicon requests with 204 No Content to prevent 404 logs.

    Returns:
        Response with status 204.
    """
    return Response(status_code=204)
