"""API for the dashboard: settings, status, MCP switch and logs."""

import contextlib
import os

import psutil
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from .. import library
from ..config import GEN, MODELS_DIR, ROOT, GenerationConfig
from ..jobs import queue
from ..logs import log, read_log
from ..memory import process_memory
from ..prompts import prompt_guide
from .mcp_endpoint import MCP_URL, McpSwitch

router = APIRouter(prefix="/api")


class McpState(BaseModel):
    enabled: bool


@router.get("/config")
def config() -> GenerationConfig:
    return GEN


_process = psutil.Process()


def _claude_processes() -> list[int]:
    """MCP servers that clients started themselves. Each may hold its own model."""
    command = [str(ROOT / "main.py"), "mcp"]
    found = []
    for process in psutil.process_iter(["cmdline"]):
        if (process.info["cmdline"] or [])[-2:] == command:
            with contextlib.suppress(psutil.Error):  # it may have just ended
                found.append(process_memory(process.pid))
    return found


@router.get("/status")
def status() -> dict:
    tracks = library.list_tracks()
    recent = tracks[:20]
    music = sum(t["seconds"] for t in recent)
    memory = psutil.virtual_memory()
    clients = _claude_processes()
    return {
        "generating": any(j["status"] == "running" for j in list(queue.jobs.values())),
        "model_loaded": queue.loaded,
        "model_disk": sum(f.stat().st_size for f in MODELS_DIR.rglob("*") if f.is_file()),
        "app_memory": process_memory(_process.pid),
        "system_memory_free": memory.available,
        "system_memory_total": memory.total,
        "app_cpu": _process.cpu_percent() / (os.cpu_count() or 1),
        "tracks": len(tracks),
        "seconds_per_music_second": sum(t["took_seconds"] for t in recent) / music
        if music
        else None,
        "mcp_enabled": McpSwitch.enabled,
        "mcp_url": MCP_URL,
        "mcp_command": f"claude mcp add --transport http musicgen-web {MCP_URL}",
        "client_processes": len(clients),
        "client_memory": sum(clients),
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


@router.get("/prompt-guide", response_class=PlainTextResponse)
def guide(model: str | None = None) -> str:
    try:
        return prompt_guide(model)
    except ValueError as error:
        raise HTTPException(404, str(error)) from None
