"""Saved tracks: details in SQLite, audio as WAV files."""
import sqlite3
from contextlib import closing
from pathlib import Path

from .config import AUDIO_DIR, DATA_DIR
from .logs import log

FIELDS = ("id", "prompt", "seconds", "seed", "guidance", "temperature",
          "file", "created", "took_seconds", "model")


def _db():
    db = sqlite3.connect(DATA_DIR / "music.db", timeout=10)
    db.row_factory = sqlite3.Row
    return db


with closing(_db()) as _setup, _setup:
    _setup.execute(
        "CREATE TABLE IF NOT EXISTS tracks (id TEXT PRIMARY KEY, prompt TEXT, seconds REAL, "
        "seed INTEGER, guidance REAL, temperature REAL, file TEXT, created REAL, took_seconds REAL)")
    if "model" not in [column["name"] for column in _setup.execute("PRAGMA table_info(tracks)")]:
        # Tracks from before models could be chosen were all made with the 8-bit one.
        _setup.execute("ALTER TABLE tracks ADD COLUMN model TEXT DEFAULT 'small-8bit'")


def add_track(track):
    with closing(_db()) as db, db:
        db.execute(f"INSERT INTO tracks ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
                   [track[f] for f in FIELDS])


def _track(row):
    return dict(row) | {"path": str(AUDIO_DIR / row["file"])}


def list_tracks():
    with closing(_db()) as db:
        return [_track(r) for r in db.execute("SELECT * FROM tracks ORDER BY created DESC")]


def get_track(track_id):
    with closing(_db()) as db:
        row = db.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
    return _track(row) if row else None


def delete_track(track_id):
    track = get_track(track_id)
    if not track:
        return False
    Path(track["path"]).unlink(missing_ok=True)
    with closing(_db()) as db, db:
        db.execute("DELETE FROM tracks WHERE id = ?", (track_id,))
    log.info("%s deleted", track_id)
    return True
