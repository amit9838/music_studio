"""Web UI and JSON API. Run: .venv/bin/python app.py"""
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

import studio

WEB = studio.CONFIG["web"]
app = FastAPI(title="Music Studio")
# Stops other websites from reaching this server through DNS tricks.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", WEB["host"]])
queue = studio.Studio()


class MusicRequest(BaseModel):
    prompt: str
    seconds: float | None = None
    seed: int | None = None
    guidance: float | None = None
    temperature: float | None = None


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(studio.ROOT / "static" / "index.html")


@app.get("/api/config")
def config():
    return studio.GEN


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


if __name__ == "__main__":
    uvicorn.run(app, host=WEB["host"], port=WEB["port"])
