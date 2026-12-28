"""API for the dashboard: settings, status, MCP switch and logs."""

import contextlib
import os
import sys
from pathlib import Path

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


def _is_our_server(process: psutil.Process) -> bool:
    """Whether this runs "main.py mcp" from this folder, by a full or a relative path."""
    command = process.info["cmdline"] or []
    if len(command) < 3 or command[-1] != "mcp" or Path(command[-2]).name != "main.py":
        return False
    script = Path(command[-2])
    if not script.is_absolute():
        script = Path(process.cwd()) / script
    return script.resolve() == ROOT / "main.py"


def _client_processes() -> list[tuple[int, float, int, float]]:
    """Id, start time, memory and CPU use of servers that clients started. Each may hold a model."""
    found = []
    for process in psutil.process_iter(["cmdline"]):
        with contextlib.suppress(psutil.Error):  # it may have just ended
            if _is_our_server(process):
                # process_iter keeps its objects, so this is the use since the last call.
                found.append(
                    (
                        process.pid,
                        process.create_time(),
                        process_memory(process.pid),
                        process.cpu_percent(),
                    )
                )
    return found


@router.get("/status")
def status() -> dict:
    tracks = library.list_tracks()
    memory = psutil.virtual_memory()
    servers = _client_processes()
    names = clients.names(pid for pid, *_ in servers)
    cores = os.cpu_count() or 1
    return {
        "generating": any(j["status"] == "running" for j in list(queue.jobs.values())),
        "model_disk": sum(f.stat().st_size for f in MODELS_DIR.rglob("*") if f.is_file()),
        "app_memory": process_memory(_process.pid),
        "system_memory_free": memory.available,
        "system_memory_total": memory.total,
        "app_cpu": _process.cpu_percent() / cores,
        "tracks": len(tracks),
        "synth": synth.describe()
        | {
            "pieces": sum(t["model"] == synth.MODEL for t in tracks),
            "total": synth.SOUNDFONT_SIZE,
        },
        "mcp_enabled": McpSwitch.enabled,
        "mcp_url": MCP_URL,
        "mcp_config": _MCP_CONFIG,
        "clients": names + (clients.recent() if McpSwitch.enabled else []),
        "servers": [
            {"pid": pid, "name": name, "started": started, "memory": used}
            for name, (pid, started, used, _) in zip(names, servers, strict=True)
        ],
        "client_processes": len(servers),
        "client_memory": sum(used for _, _, used, _ in servers),
        "client_cpu": sum(cpu for *_, cpu in servers) / cores,
    }


@router.put("/mcp")
def set_mcp(state: McpState) -> dict:
    if McpSwitch.enabled != state.enabled:
        McpSwitch.enabled = state.enabled
        log.info("MCP server %s", f"started at {MCP_URL}" if state.enabled else "stopped")
    return {"enabled": McpSwitch.enabled}


@router.delete("/mcp/servers/{pid}", status_code=204)
def stop_server(pid: int) -> None:
    """Stop an MCP server that a client started. Refuses any other process."""
    try:
        process = next(p for p in psutil.process_iter(["cmdline"]) if p.pid == pid)
        if not _is_our_server(process):
            raise HTTPException(404, "That is not a server of this app")
        process.terminate()
        process.wait(timeout=5)
    except (StopIteration, psutil.NoSuchProcess):
        raise HTTPException(404, "That server has already stopped") from None
    except psutil.TimeoutExpired:
        raise HTTPException(409, "The server is still stopping. Try again in a moment.") from None
    except psutil.AccessDenied:
        raise HTTPException(403, "This app is not allowed to stop that server") from None
    log.info("Stopped the MCP server that a client started (process %s)", pid)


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
