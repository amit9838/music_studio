"""Builds and runs the web app."""
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..config import WEB
from ..logs import log, setup_logging
from ..mcp_server import mcp
from . import mcp_endpoint, models, routes, system

INDEX = Path(__file__).resolve().parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Music Studio", lifespan=lifespan)
app.include_router(routes.router)
app.include_router(models.router)
app.include_router(system.router)
app.router.routes.extend(mcp_endpoint.routes)
app.add_middleware(mcp_endpoint.McpSwitch)
# Stops other websites from reaching this server through DNS tricks.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", WEB["host"]])


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(INDEX)


def main():
    with socket.socket() as probe:
        if probe.connect_ex((WEB["host"], WEB["port"])) == 0:
            sys.exit(f"Port {WEB['port']} is in use. The app may already be running: "
                     f"http://{WEB['host']}:{WEB['port']}")
    setup_logging("web")
    log.info("Web app started at http://%s:%s", WEB["host"], WEB["port"])
    uvicorn.run(app, host=WEB["host"], port=WEB["port"])
