"""Builds and runs the web app."""

import socket
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..bridge import APP
from ..config import VERSION, WEB
from ..logs import log, setup_logging
from ..mcp_server import mcp
from . import files, mcp_endpoint, page_mcp

STATIC_DIR = Path(__file__).resolve().parent / "static"


class FreshStaticFiles(StaticFiles):
    """Makes browsers check for new versions, so an update never mixes old and new files."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run(), page_mcp.page.session_manager.run():
        yield


def create_app() -> FastAPI:
    # The page and clients use MCP, so there is no JSON API to document.
    app = FastAPI(
        title="Music Studio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.include_router(files.router)
    app.router.routes.extend(mcp_endpoint.routes + page_mcp.routes)
    app.mount("/static", FreshStaticFiles(directory=STATIC_DIR), name="static")
    app.add_middleware(mcp_endpoint.McpSwitch)
    # Stops other websites from reaching this server through DNS tricks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", WEB.host])

    @app.get("/health", include_in_schema=False)
    def health() -> dict:
        """Tells "main.py mcp" that this is the studio, and which version."""
        return {"app": APP, "version": VERSION}

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()


def run() -> None:
    with socket.socket() as probe:
        if probe.connect_ex((WEB.host, WEB.port)) == 0:
            sys.exit(f"Port {WEB.port} is in use. The app may already be running: {WEB.url}")
    setup_logging("web")
    log.info("Web app started at %s", WEB.url)
    uvicorn.run(app, host=WEB.host, port=WEB.port)
