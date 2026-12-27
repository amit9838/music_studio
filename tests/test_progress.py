import json
import subprocess
import sys

import psutil

from server import progress
from server.jobs import queue


def test_progress_is_shared_until_the_clip_is_done(client, ready, monkeypatch):
    seen = []

    def share(jobs):
        progress.share(jobs)
        seen.extend((j["status"], j["progress"], j["external"]) for j in progress.shared())

    monkeypatch.setattr(queue, "on_change", share)
    queue.wait(queue.submit("calm piano", 1)["id"], 5)
    assert seen[0] == ("queued", 0, True)
    assert ("running", 60, True) in seen
    assert client.get("/api/jobs").json() == []
    assert list(progress.FOLDER.iterdir()) == []


def test_jobs_of_an_ended_process_are_dropped():
    process = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    progress.FOLDER.mkdir(exist_ok=True)
    file = progress.FOLDER / f"{process.pid}.json"
    started = psutil.Process(process.pid).create_time()
    file.write_text(json.dumps({"started": started, "jobs": [{"id": "a", "created": 1}]}))
    assert [job["id"] for job in progress.shared()] == ["a"]
    process.communicate(b"\n")
    assert progress.shared() == []
    assert not file.exists()
