"""Lets the dashboard show clips being made by servers that MCP clients started themselves.

Each of those processes keeps a small file of its unfinished jobs, which the web app reads.
"""

import json
import os

import psutil

from .config import DATA_DIR
from .jobs import Job
from .logs import log

FOLDER = DATA_DIR / "progress"
SHOWN = ("id", "status", "progress", "prompt", "seconds", "model", "created", "client")


def share(jobs: list[Job]) -> None:
    """Replace this process's file. A problem here must never stop a clip."""
    file = FOLDER / f"{os.getpid()}.json"
    try:
        if not jobs:
            file.unlink(missing_ok=True)
            return
        FOLDER.mkdir(exist_ok=True)
        started = psutil.Process().create_time()
        draft = file.with_suffix(".tmp")
        shown = [{key: getattr(job, key) for key in SHOWN} for job in jobs]
        draft.write_text(json.dumps({"started": started, "jobs": shown}))
        draft.replace(file)  # readers never see a half-written file
    except OSError as exc:
        log.warning("Could not share progress with the dashboard: %s", exc)


def shared() -> list[dict]:
    """Unfinished jobs of the other processes, oldest first."""
    found = []
    for file in FOLDER.glob("*.json"):
        try:
            data = json.loads(file.read_text())
            running = psutil.Process(int(file.stem)).create_time() == data["started"]
        except OSError:
            continue  # its jobs just finished, or it is writing them right now
        except psutil.NoSuchProcess:
            running = False
        if running:
            found += [job | {"external": True, "pid": int(file.stem)} for job in data["jobs"]]
        else:
            file.unlink(missing_ok=True)  # that process ended in the middle of a clip
    return sorted(found, key=lambda job: job["created"])
