"""API for the dashboard: settings, status, MCP switch and logs."""

import os
import sys

import psutil
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from .. import clients, library, synth
from ..config import GEN, MODELS_DIR, ROOT, VERSION
from ..jobs import queue
from ..logs import clear_log, log, read_log
from ..memory import process_memory
from ..prompts import prompt_guide
from .mcp_endpoint import MCP_URL, McpSwitch

router = APIRouter(prefix="/api")


class McpState(BaseModel):
    enabled: bool


@router.get("/config")
def config() -> dict:
    """The app's version and its generation defaults."""
    return GEN.model_dump() | {"version": VERSION}


_process = psutil.Process()
# The form most MCP clients use for a server that they start themselves.
_MCP_CONFIG = {
    "mcpServers": {"musicgen": {"command": sys.executable, "args": [str(ROOT / "main.py"), "mcp"]}}
}


@router.get("/status")
def status() -> dict:
    tracks = library.list_tracks()
    memory = psutil.virtual_memory()
    return {
        "generating": any(j.status == "running" for j in list(queue.jobs.values())),
        "model_disk": sum(f.stat().st_size for f in MODELS_DIR.rglob("*") if f.is_file()),
        "app_memory": process_memory(_process.pid),
        "system_memory_free": memory.available,
        "system_memory_total": memory.total,
        "app_cpu": _process.cpu_percent() / (os.cpu_count() or 1),
        "tracks": len(tracks),
        "synth": synth.describe()
        | {
            "pieces": sum(t["model"] == synth.MODEL for t in tracks),
            "total": synth.SOUNDFONT_SIZE,
        },
        "mcp_enabled": McpSwitch.enabled,
        "mcp_url": MCP_URL,
        "mcp_config": _MCP_CONFIG,
        "clients": clients.recent() if McpSwitch.enabled else [],
    }


@router.put("/mcp")
def set_mcp(state: McpState) -> dict:
    if McpSwitch.enabled != state.enabled:
        McpSwitch.enabled = state.enabled
        log.info("MCP server %s", f"started at {MCP_URL}" if state.enabled else "stopped")
    return {"enabled": McpSwitch.enabled}


@router.get("/logs", response_class=PlainTextResponse)
def logs() -> str:
    return read_log()


@router.delete("/logs", status_code=204)
def delete_logs() -> None:
    clear_log()


@router.get("/prompt-guide", response_class=PlainTextResponse)
def guide(model: str | None = None) -> str:
    try:
        return prompt_guide(model)
    except ValueError as error:
        raise HTTPException(404, str(error)) from None
