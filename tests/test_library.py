import sqlite3
from contextlib import closing

from server import library


def test_upgrades_old_library(tmp_path, monkeypatch):
    with closing(sqlite3.connect(tmp_path / "music.db")) as db, db:
        db.execute(
            "CREATE TABLE tracks (id TEXT PRIMARY KEY, prompt TEXT, seconds REAL, seed INTEGER, "
            "guidance REAL, temperature REAL, file TEXT, created REAL, took_seconds REAL)"
        )
        db.execute("INSERT INTO tracks VALUES ('old', 'x', 5, 1, 3, 1, 'old.wav', 1, 8)")
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    [track] = library.list_tracks()
    assert (track["id"], track["model"]) == ("old", "small-8bit")
