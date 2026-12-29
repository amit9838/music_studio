"""The MCP endpoint that the web page uses, at /mcp/studio: everything the page can do.

AI clients use /mcp, which has only the music tools. These tools can delete tracks and
models and download gigabytes, so they are kept off it. Each one returns an object.
"""

import asyncio
import os
import sys
from typing import Any

import psutil
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .. import clients, library, studio, synth
from ..config import GEN, MODELS_DIR, ROOT, VERSION, WEB
from ..jobs import queue
from ..logs import clear_log, log, read_log
from ..memory import process_memory
from ..model import download
from ..prompts import prompt_guide
from . import mcp_endpoint
from .mcp_endpoint import MCP_URL, McpSwitch

PATH = "/mcp/studio"
Result = dict[str, Any]

page = FastMCP(
    "music-studio-page",
    streamable_http_path=PATH,
    stateless_http=True,  # each call stands alone, so the page needs no session
    json_response=True,
    # Only this page may use it, never another site or another program's page on this computer.
    transport_security=TransportSecuritySettings(
        allowed_hosts=[f"{WEB.host}:{WEB.port}", f"localhost:{WEB.port}"],
        allowed_origins=[WEB.url, f"http://localhost:{WEB.port}"],
    ),
)
routes = page.streamable_http_app().routes

_process = psutil.Process()
# The form most MCP clients use for a server that they start themselves.
_MCP_CONFIG = {
    "mcpServers": {"musicgen": {"command": sys.executable, "args": [str(ROOT / "main.py"), "mcp"]}}
}
DONE: Result = {"ok": True}


def _connections() -> list[Result]:
    """Clients that are still connected, and whether each one is making a clip now."""
    if not McpSwitch.enabled:
        return []
    working = {j.connection for j in list(queue.jobs.values()) if j.status == "running"}
    return [
        client | {"working": client["id"] in working}
        for client in clients.recent()
        if mcp_endpoint.is_open(client["id"])
    ]


def _status() -> Result:
    tracks = library.list_tracks()
    memory = psutil.virtual_memory()
    return {
        "version": VERSION,
        "defaults": GEN.model_dump(),
        "jobs": [job.public() for job in queue.shown()],
        "tracks": tracks,
        "models": studio.models(),
        "synth": synth.describe()
        | {
            "pieces": sum(t["model"] == synth.MODEL for t in tracks),
            "total": synth.SOUNDFONT_SIZE,
        },
        "system": {
            "model_disk": sum(f.stat().st_size for f in MODELS_DIR.rglob("*") if f.is_file()),
            "app_memory": process_memory(_process.pid),
            "app_cpu": _process.cpu_percent() / (os.cpu_count() or 1),
            "memory_free": memory.available,
            "memory_total": memory.total,
        },
        "mcp": {
            "enabled": McpSwitch.enabled,
            "url": MCP_URL,
            "config": _MCP_CONFIG,
            "clients": _connections(),
        },
    }


@page.tool()
async def studio_status() -> Result:
    """Everything the page shows: jobs, tracks, models, FluidSynth, this computer and MCP."""
    return await asyncio.to_thread(_status)


@page.tool()
def queue_music(
    prompt: str,
    seconds: float | None = None,
    seed: int | None = None,
    guidance: float | None = None,
    temperature: float | None = None,
) -> Result:
    """Queue a clip with the model in use, and return the job without waiting for it."""
    return queue.submit(prompt, seconds, seed, guidance, temperature).public()


@page.tool()
def remove_job(id: str) -> Result:
    """Cancel an unfinished job, or dismiss a failed one."""
    queue.remove(id)
    return DONE


@page.tool()
async def delete_tracks(ids: list[str]) -> Result:
    """Delete tracks and their audio and MIDI files. Those that exist go even if some do not."""
    if not ids:
        raise ValueError("ids must name at least one track")
    ids = list(dict.fromkeys(ids))

    def delete() -> list[str]:
        return [id for id in ids if not library.delete_track(id)]

    if missing := await asyncio.to_thread(delete):
        others = " The others were deleted." if len(missing) < len(ids) else ""
        raise ValueError(f"No track has the id {', '.join(missing)}.{others}")
    return DONE


@page.tool()
def choose_model(id: str) -> Result:
    """Use this model for new clips and put it in memory."""
    studio.choose_model(id)
    return DONE


@page.tool()
def stop_model() -> Result:
    """Free the model's memory now."""
    queue.unmount()
    return DONE


@page.tool()
def download_model(id: str) -> Result:
    """Download a model in the background, continuing any partial files."""
    download.start(id)
    return DONE


@page.tool()
def cancel_download() -> Result:
    """Stop the download. Its partial files are kept, so it can continue later."""
    download.cancel()
    return DONE


@page.tool()
def delete_model(id: str) -> Result:
    """Delete a model's files. Tracks made with it are kept."""
    studio.delete_model(id)
    return DONE


@page.tool()
def set_mcp(enabled: bool) -> Result:
    """Let MCP clients use the studio, or refuse them all."""
    if McpSwitch.enabled != enabled:
        McpSwitch.enabled = enabled
        log.info("MCP server %s", f"started at {MCP_URL}" if enabled else "stopped")
    return {"enabled": enabled}


@page.tool()
async def stop_client(id: str) -> Result:
    """End one client's connection. A clip that it asked for is still finished and saved."""
    name = next((c["name"] for c in clients.recent() if c["id"] == id), "MCP")
    if not await mcp_endpoint.disconnect(id):
        raise ValueError("That client has already disconnected")
    clients.forget(id)
    log.info("Stopped the connection of %s", name)
    return DONE


@page.tool()
async def read_logs() -> Result:
    """The newest 1,000 lines of the log, oldest first."""
    return {"text": await asyncio.to_thread(read_log)}


@page.tool()
def clear_logs() -> Result:
    """Empty the log and delete the older one."""
    clear_log()
    return DONE


@page.tool()
def model_guide(id: str | None = None) -> Result:
    """The prompt guide of a model, or of the one in use."""
    return {"text": prompt_guide(id)}
