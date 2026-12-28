"""Saved tracks: details in SQLite, audio as WAV files."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from functools import cache
from pathlib import Path
from typing import Any

from .config import AUDIO_DIR, DATA_DIR
from .logs import log

FIELDS = (
    "id",
    "prompt",
    "seconds",
    "seed",
    "guidance",
    "temperature",
    "file",
    "created",
    "took_seconds",
    "model",
)


Track = dict[str, Any]


@cache
def _prepare(path: Path) -> None:
    """Create or upgrade the database, once per process."""
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")  # others wait here until the setup is done
        db.execute(
            "CREATE TABLE IF NOT EXISTS tracks (id TEXT PRIMARY KEY, prompt TEXT, seconds REAL, "
            "seed INTEGER, guidance REAL, temperature REAL, file TEXT, created REAL, "
            "took_seconds REAL)"
        )
        if "model" not in [column[1] for column in db.execute("PRAGMA table_info(tracks)")]:
            # Tracks from before models could be chosen were all made with the 8-bit one.
            db.execute("ALTER TABLE tracks ADD COLUMN model TEXT DEFAULT 'small-8bit'")


@contextmanager
def _database() -> Iterator[sqlite3.Connection]:
    """Open the library, commit on success and always close it."""
    path = DATA_DIR / "music.db"
    _prepare(path)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def _size(file: Path) -> int:
    try:
        return file.stat().st_size
    except FileNotFoundError:
        return 0


def _to_track(row: sqlite3.Row) -> Track:
    path = AUDIO_DIR / row["file"]
    midi = path.with_suffix(".mid")  # only written pieces have one
    size = _size(path) + _size(midi)
    track = dict(row) | {"path": str(path), "bytes": size}
    return track | {"midi_path": str(midi)} if midi.is_file() else track


def add_track(track: Track) -> None:
    columns = ", ".join(FIELDS)
    marks = ", ".join("?" * len(FIELDS))
    with _database() as db:
        db.execute(f"INSERT INTO tracks ({columns}) VALUES ({marks})", [track[f] for f in FIELDS])


def list_tracks() -> list[Track]:
    with _database() as db:
        return [_to_track(r) for r in db.execute("SELECT * FROM tracks ORDER BY created DESC")]


def get_track(track_id: str) -> Track | None:
    with _database() as db:
        row = db.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
    return _to_track(row) if row else None


def delete_track(track_id: str) -> bool:
    track = get_track(track_id)
    if not track:
        return False
    Path(track["path"]).unlink(missing_ok=True)
    Path(track["path"]).with_suffix(".mid").unlink(missing_ok=True)
    with _database() as db:
        db.execute("DELETE FROM tracks WHERE id = ?", (track_id,))
    log.info("%s deleted", track_id)
    return True
