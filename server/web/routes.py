"""API for making music: jobs and tracks."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import library, progress
from ..jobs import UNFINISHED, queue

router = APIRouter(prefix="/api")


class MusicRequest(BaseModel):
    prompt: str
    seconds: float | None = None
    seed: int | None = None
    guidance: float | None = None
    temperature: float | None = None


@router.get("/jobs")
def jobs() -> list[dict]:
    """Unfinished and failed jobs, oldest first, then those of servers MCP clients started."""
    own = [j for j in list(queue.jobs.values()) if j["status"] in (*UNFINISHED, "failed")]
    return own + progress.shared()


@router.post("/jobs", status_code=202)
def create_job(request: MusicRequest) -> dict:
    try:
        return queue.submit(**request.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/jobs/{job_id}")
def job(job_id: str) -> dict:
    if job_id not in queue.jobs:
        raise HTTPException(404, "Job not found")
    return queue.jobs[job_id]


@router.delete("/jobs/{job_id}", status_code=204)
def remove_job(job_id: str) -> None:
    """Cancel an unfinished job, or dismiss a failed one."""
    found = queue.jobs.get(job_id)
    if found and found["status"] == "failed":
        del queue.jobs[job_id]
    elif not queue.cancel(job_id):
        raise HTTPException(404, "No unfinished job with that id")


@router.get("/tracks")
def tracks() -> list[dict]:
    return library.list_tracks()


@router.get("/tracks/{track_id}/audio")
def audio(track_id: str, download: bool = False) -> FileResponse:
    track = library.get_track(track_id)
    if not track or not Path(track["path"]).is_file():
        raise HTTPException(404, "Track not found")
    return FileResponse(
        track["path"],
        media_type="audio/wav",
        filename=track["file"],
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/tracks/{track_id}/midi")
def midi(track_id: str) -> FileResponse:
    """The notes of a written piece, as a download."""
    track = library.get_track(track_id)
    if not track or "midi_path" not in track:
        raise HTTPException(404, "This track has no MIDI file")
    path = Path(track["midi_path"])
    return FileResponse(path, media_type="audio/midi", filename=path.name)


@router.delete("/tracks/{track_id}", status_code=204)
def delete_track(track_id: str) -> None:
    if not library.delete_track(track_id):
        raise HTTPException(404, "Track not found")
