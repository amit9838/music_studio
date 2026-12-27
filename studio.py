"""Settings, track library and generation queue shared by the web UI and MCP server."""
import fcntl
import logging
import queue
import random
import re
import sqlite3
import threading
import time
import tomllib
import uuid
from contextlib import closing
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent
CONFIG = tomllib.loads((ROOT / "config.toml").read_text())
GEN = CONFIG["generation"]
MODEL_DIR = ROOT / CONFIG["paths"]["model"]
DATA_DIR = ROOT / CONFIG["paths"]["data"]
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = DATA_DIR / "music.log"
log = logging.getLogger("musicgen")
log.addHandler(logging.NullHandler())

FIELDS = ("id", "prompt", "seconds", "seed", "guidance", "temperature",
          "file", "created", "took_seconds")


class Cancelled(Exception):
    pass


def setup_logging(source):
    """Write to the shared log file. source names the process: web or mcp."""
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 1_000_000:
        LOG_FILE.replace(LOG_FILE.with_suffix(".old.log"))
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        f"%(asctime)s [{source}] %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def read_log(lines=200):
    if not LOG_FILE.exists():
        return ""
    with open(LOG_FILE, "rb") as f:
        f.seek(max(0, LOG_FILE.stat().st_size - 100_000))
        return "\n".join(f.read().decode("utf-8", "replace").splitlines()[-lines:])


def prompt_guide():
    text = (ROOT / "prompt_guide.md").read_text()
    for key in ("max_seconds", "default_seconds"):
        text = text.replace("{" + key + "}", str(GEN[key]))
    return text


def _db():
    db = sqlite3.connect(DATA_DIR / "music.db", timeout=10)
    db.row_factory = sqlite3.Row
    return db


with closing(_db()) as _setup, _setup:
    _setup.execute(
        "CREATE TABLE IF NOT EXISTS tracks (id TEXT PRIMARY KEY, prompt TEXT, seconds REAL, "
        "seed INTEGER, guidance REAL, temperature REAL, file TEXT, created REAL, took_seconds REAL)")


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


class Studio:
    """Runs one generation at a time on a background thread."""

    def __init__(self):
        self.jobs = {}
        self.model_loaded = False
        self._events = {}
        self._pending = queue.Queue()
        self._start_lock = threading.Lock()
        self._thread = None

    def submit(self, prompt, seconds=None, seed=None, guidance=None, temperature=None):
        prompt = prompt.strip()
        seconds = GEN["default_seconds"] if seconds is None else seconds
        guidance = GEN["guidance"] if guidance is None else guidance
        temperature = GEN["temperature"] if temperature is None else temperature
        if not prompt or len(prompt) > 500:
            raise ValueError("prompt must be 1 to 500 characters")
        if not 1 <= seconds <= GEN["max_seconds"]:
            raise ValueError(f"seconds must be between 1 and {GEN['max_seconds']}")
        if seed is not None and not 0 <= seed < 2**31:
            raise ValueError("seed must be between 0 and 2147483647")
        if not 1 <= guidance <= 10:
            raise ValueError("guidance must be between 1 and 10")
        if not 0.1 <= temperature <= 2:
            raise ValueError("temperature must be between 0.1 and 2")
        import download_model  # imported here because it uses this module
        if not download_model.installed():
            raise ValueError("The music model is not downloaded. Press Download in the web UI, or run: "
                             f"cd '{ROOT}' && .venv/bin/python download_model.py")
        job = {"id": uuid.uuid4().hex[:8], "status": "queued", "progress": 0,
               "prompt": prompt, "seconds": seconds,
               "seed": random.randrange(2**31) if seed is None else seed,
               "guidance": guidance, "temperature": temperature, "created": time.time()}
        self.jobs[job["id"]] = job
        self._events[job["id"]] = threading.Event()
        self._pending.put(job)
        log.info("%s queued: %gs, seed %s, %r", job["id"], seconds, job["seed"], prompt)
        with self._start_lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        return job

    def wait(self, job_id, timeout):
        self._events[job_id].wait(timeout)
        return self.jobs[job_id]

    def cancel(self, job_id):
        job = self.jobs.get(job_id)
        if not job or job["status"] not in ("queued", "running"):
            return False
        job["cancel"] = True
        return True

    def _work(self):
        model = None
        while True:
            try:
                job = self._pending.get(timeout=GEN["idle_unload_seconds"] if model else None)
            except queue.Empty:
                model = None
                self.model_loaded = False
                log.info("Model unloaded after being idle")
                continue
            try:
                self._check(job)
                # The web UI and MCP server are separate processes: take turns on the CPU.
                with open(DATA_DIR / ".generate.lock", "w") as lock:
                    while True:
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                            break
                        except BlockingIOError:
                            self._check(job)
                            time.sleep(0.5)
                    job["status"] = "running"
                    if model is None:
                        from musicgen import MusicGen
                        started = time.monotonic()
                        model = MusicGen(MODEL_DIR, threads=GEN["threads"])
                        self.model_loaded = True
                        log.info("Model loaded in %.1fs", time.monotonic() - started)
                    self._generate(model, job)
                job["status"] = "done"
                log.info("%s done in %ss: %s", job["id"], job["took_seconds"], job["file"])
            except Cancelled:
                job["status"] = "cancelled"
                log.info("%s cancelled", job["id"])
            except Exception as exc:
                job.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                log.exception("%s failed", job["id"])
            finally:
                self._events[job["id"]].set()

    @staticmethod
    def _check(job):
        if job.get("cancel"):
            raise Cancelled

    def _generate(self, model, job):
        def progress(fraction):
            self._check(job)
            job["progress"] = round(fraction * 100)

        started = time.monotonic()
        audio = model.generate(job["prompt"], job["seconds"], seed=job["seed"],
                               guidance=job["guidance"], temperature=job["temperature"],
                               progress=progress)
        peak = float(np.abs(audio).max())
        if peak > 0.99:
            audio = audio * (0.99 / peak)
        slug = re.sub(r"[^a-z0-9]+", "-", job["prompt"].lower())[:40].strip("-") or "music"
        job["file"] = f"{slug}-{job['id']}.wav"
        job["path"] = str(AUDIO_DIR / job["file"])
        sf.write(job["path"], audio, 32_000)
        job["took_seconds"] = round(time.monotonic() - started, 1)
        with closing(_db()) as db, db:
            db.execute(f"INSERT INTO tracks ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
                       [job[f] for f in FIELDS])
