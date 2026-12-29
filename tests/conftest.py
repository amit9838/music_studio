"""Points the app at a temporary folder before it is imported, and fakes the models."""

import os
import tempfile
import time
from pathlib import Path

# Windows cannot delete files that are still open, such as the log, when the tests end.
_TEMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
_folder = Path(_TEMP.name).as_posix()  # a backslash would be an escape in TOML
_config = Path(_TEMP.name) / "config.toml"
_config.write_text(f'[paths]\nmodels = "{_folder}/models"\ndata = "{_folder}/data"\n')
os.environ["MUSIC_STUDIO_CONFIG"] = str(_config)

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import library  # noqa: E402
from server.config import DATA_DIR, MODELS_DIR  # noqa: E402
from server.jobs import queue  # noqa: E402
from server.model import catalog, engine  # noqa: E402
from server.web.app import app  # noqa: E402
from server.web.mcp_endpoint import McpSwitch  # noqa: E402

assert str(DATA_DIR).startswith(_TEMP.name), "tests must never touch real data"


class FakeModel:
    sample_rate = 32_000

    def generate(self, prompt, seconds=10, seed=0, guidance=3, temperature=1, progress=None):
        if "explode" in prompt:
            raise RuntimeError("boom")
        for step in range(5):
            progress((step + 1) / 5)
            if "slow" in prompt:
                time.sleep(0.1)
        return np.full(int(seconds * self.sample_rate), 2.0, dtype=np.float32)

    def close(self):
        pass


def install(model_id):
    """Create empty files of the right size, so the model counts as downloaded."""
    catalog.folder(model_id).mkdir(parents=True, exist_ok=True)
    for path, (size, _) in catalog.files(model_id).items():
        with open(catalog.local(model_id, path), "wb") as file:
            file.truncate(size)


def wait_for(condition):
    for _ in range(500):
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(engine, "load", lambda model_id: FakeModel())
    yield
    for job in list(queue.jobs.values()):
        queue.cancel(job.id)
        queue.wait(job.id, 5)
    queue.jobs.clear()
    queue.unmount()
    wait_for(lambda: queue.mount_state()["state"] == "unmounted")
    for track in library.list_tracks():
        library.delete_track(track["id"])
    for file in MODELS_DIR.rglob("*"):
        if file.is_file():
            file.unlink()
    (DATA_DIR / "active_model").unlink(missing_ok=True)
    McpSwitch.enabled = True


@pytest.fixture
def ready():
    install("small-8bit")


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url="http://127.0.0.1:8000") as test_client:
        yield test_client


PAGE_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-06-18",
}


class ToolFailed(Exception):
    """A page tool answered with an error."""


def call(client, name, headers=None, **arguments):
    """Call a tool of the page's endpoint over HTTP, the way the page's mcp.js does."""
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    message["params"] = {"name": name, "arguments": arguments}
    reply = client.post("/mcp/studio", json=message, headers=PAGE_HEADERS | (headers or {}))
    assert reply.status_code == 200, reply.text
    result = reply.json()["result"]
    if result["isError"]:
        raise ToolFailed(result["content"][0]["text"])
    return result["structuredContent"]
