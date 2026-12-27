import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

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


def test_many_can_open_a_new_library_at_once(tmp_path):
    for attempt in range(20):
        path = tmp_path / f"{attempt}.db"
        start = Barrier(8)

        def prepare(path=path, start=start):
            start.wait()
            library._prepare.__wrapped__(path)

        with ThreadPoolExecutor(8) as pool:
            for result in [pool.submit(prepare) for _ in range(8)]:
                result.result()
