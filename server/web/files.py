"""The audio and MIDI files of saved tracks, for the page's player and download links."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .. import library

router = APIRouter(prefix="/tracks")


@router.get("/{track_id}/audio")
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


@router.get("/{track_id}/midi")
def midi(track_id: str) -> FileResponse:
    """The notes of a written piece, as a download."""
    track = library.get_track(track_id)
    if not track or "midi_path" not in track:
        raise HTTPException(404, "This track has no MIDI file")
    path = Path(track["midi_path"])
    return FileResponse(path, media_type="audio/midi", filename=path.name)
