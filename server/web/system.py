"""API for the dashboard: settings, model files, status, MCP switch and logs."""
import os

import psutil
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from .. import library
from ..config import GEN, MODEL_DIR, ROOT, prompt_guide
from ..jobs import queue
from ..logs import log, read_log
from ..model import download
from .mcp_endpoint import MCP_URL, McpSwitch

router = APIRouter(prefix="/api")


class McpState(BaseModel):
    enabled: bool


@router.get("/config")
def config():
    return GEN


@router.get("/model")
def model():
    return download.status()


@router.post("/model/download", status_code=202)
def start_model_download():
    download.start()
    return download.status()


_process = psutil.Process()


def _claude_processes():
    """MCP servers that clients started themselves. Each may hold its own model."""
    script = str(ROOT / "mcp_server.py")
    found = []
    for process in psutil.process_iter(["cmdline", "memory_info"]):
        if script in (process.info["cmdline"] or []) and process.info["memory_info"]:
            found.append(process.info["memory_info"].rss)
    return found


@router.get("/status")
def status():
    tracks = library.list_tracks()
    recent = tracks[:20]
    music = sum(t["seconds"] for t in recent)
    memory = psutil.virtual_memory()
    clients = _claude_processes()
    return {
        "generating": any(j["status"] == "running" for j in list(queue.jobs.values())),
        "model_loaded": queue.model_loaded,
        "model_disk": sum(f.stat().st_size for f in MODEL_DIR.glob("*") if f.is_file()),
        "app_memory": _process.memory_info().rss,
        "system_memory_free": memory.available,
        "system_memory_total": memory.total,
        "app_cpu": _process.cpu_percent() / os.cpu_count(),
        "tracks": len(tracks),
        "seconds_per_music_second": sum(t["took_seconds"] for t in recent) / music if music else None,
        "mcp_enabled": McpSwitch.enabled,
        "mcp_url": MCP_URL,
        "mcp_command": f"claude mcp add --transport http musicgen-web {MCP_URL}",
        "client_processes": len(clients),
        "client_memory": sum(clients),
    }


@router.put("/mcp")
def set_mcp(state: McpState):
    if McpSwitch.enabled != state.enabled:
        McpSwitch.enabled = state.enabled
        log.info("MCP server %s", f"started at {MCP_URL}" if state.enabled else "stopped")
    return {"enabled": McpSwitch.enabled}


@router.get("/logs", response_class=PlainTextResponse)
def logs():
    return read_log()


@router.get("/prompt-guide", response_class=PlainTextResponse)
def guide():
    return prompt_guide()
