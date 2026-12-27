"""Web UI, JSON API and optional MCP endpoint. Run: .venv/bin/python app.py"""
import os
import socket
import sys
from contextlib import asynccontextmanager

import psutil
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

import download_model
import server
import studio

WEB = studio.CONFIG["web"]
MCP_URL = f"http://{WEB['host']}:{WEB['port']}/mcp"
mcp_app = server.mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    async with server.mcp.session_manager.run():
        yield


class McpSwitch:
    """Refuses /mcp requests while the MCP server is stopped."""

    enabled = WEB["start_mcp"]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp" and not McpSwitch.enabled:
            return await JSONResponse(
                {"error": "The MCP server is stopped. Start it from the dashboard."}, 503
            )(scope, receive, send)
        await self.app(scope, receive, send)


app = FastAPI(title="Music Studio", lifespan=lifespan)
app.router.routes.extend(mcp_app.routes)
app.add_middleware(McpSwitch)
# Stops other websites from reaching this server through DNS tricks.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", WEB["host"]])
queue = server.queue  # one queue and one loaded model for the UI and /mcp


class MusicRequest(BaseModel):
    prompt: str
    seconds: float | None = None
    seed: int | None = None
    guidance: float | None = None
    temperature: float | None = None


class McpState(BaseModel):
    enabled: bool


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(studio.ROOT / "static" / "index.html")


@app.get("/api/config")
def config():
    return studio.GEN


@app.get("/api/model")
def model():
    return download_model.status()


@app.post("/api/model/download", status_code=202)
def start_model_download():
    download_model.start()
    return download_model.status()


@app.get("/api/jobs")
def jobs():
    """Unfinished and failed jobs, oldest first."""
    return [j for j in list(queue.jobs.values()) if j["status"] in ("queued", "running", "failed")]


@app.post("/api/jobs", status_code=202)
def create_job(request: MusicRequest):
    try:
        return queue.submit(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    if job_id not in queue.jobs:
        raise HTTPException(404, "Job not found")
    return queue.jobs[job_id]


@app.delete("/api/jobs/{job_id}", status_code=204)
def remove_job(job_id: str):
    """Cancel an unfinished job, or dismiss a failed one."""
    found = queue.jobs.get(job_id)
    if found and found["status"] == "failed":
        del queue.jobs[job_id]
    elif not queue.cancel(job_id):
        raise HTTPException(404, "No unfinished job with that id")


@app.get("/api/tracks")
def tracks():
    return studio.list_tracks()


@app.get("/api/tracks/{track_id}/audio")
def audio(track_id: str, download: bool = False):
    track = studio.get_track(track_id)
    if not track or not studio.Path(track["path"]).is_file():
        raise HTTPException(404, "Track not found")
    return FileResponse(track["path"], media_type="audio/wav", filename=track["file"],
                        content_disposition_type="attachment" if download else "inline")


@app.delete("/api/tracks/{track_id}", status_code=204)
def delete_track(track_id: str):
    if not studio.delete_track(track_id):
        raise HTTPException(404, "Track not found")


_process = psutil.Process()


def _claude_processes():
    """MCP servers that clients started themselves. Each may hold its own model."""
    script = str(studio.ROOT / "server.py")
    found = []
    for process in psutil.process_iter(["cmdline", "memory_info"]):
        if script in (process.info["cmdline"] or []) and process.info["memory_info"]:
            found.append(process.info["memory_info"].rss)
    return found


@app.get("/api/status")
def status():
    tracks = studio.list_tracks()
    recent = tracks[:20]
    music = sum(t["seconds"] for t in recent)
    memory = psutil.virtual_memory()
    clients = _claude_processes()
    return {
        "generating": any(j["status"] == "running" for j in list(queue.jobs.values())),
        "model_loaded": queue.model_loaded,
        "model_disk": sum(f.stat().st_size for f in studio.MODEL_DIR.glob("*") if f.is_file()),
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


@app.put("/api/mcp")
def set_mcp(state: McpState):
    if McpSwitch.enabled != state.enabled:
        McpSwitch.enabled = state.enabled
        studio.log.info("MCP server %s", f"started at {MCP_URL}" if state.enabled else "stopped")
    return {"enabled": McpSwitch.enabled}


@app.get("/api/logs", response_class=PlainTextResponse)
def logs():
    return studio.read_log()


@app.get("/api/prompt-guide", response_class=PlainTextResponse)
def guide():
    return studio.prompt_guide()


if __name__ == "__main__":
    with socket.socket() as probe:
        if probe.connect_ex((WEB["host"], WEB["port"])) == 0:
            sys.exit(f"Port {WEB['port']} is in use. The app may already be running: "
                     f"http://{WEB['host']}:{WEB['port']}")
    studio.setup_logging("web")
    studio.log.info("Web app started at http://%s:%s", WEB["host"], WEB["port"])
    uvicorn.run(app, host=WEB["host"], port=WEB["port"])
