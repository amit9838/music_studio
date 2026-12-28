import io
import re
import subprocess
import sys
import tomllib
from types import SimpleNamespace

import pytest
import soundfile as sf

from server.jobs import queue
from server.model import catalog
from server.web import system


def make(client, prompt="calm piano", **settings):
    response = client.post("/api/jobs", json={"prompt": prompt, "seconds": 1, **settings})
    assert response.status_code == 202, response.text
    return queue.wait(response.json()["id"], 10).public()


def test_page_and_assets(client):
    assert "/static/app.js" in client.get("/").text
    for name in (
        "app.js",
        "charts.js",
        "models.js",
        "tracks.js",
        "util.js",
        "icons.js",
        "style.css",
    ):
        response = client.get(f"/static/{name}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-cache"


def test_rejects_other_hosts(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_make_play_and_delete(client, ready):
    job = make(client, seed=7)
    assert (job["status"], job["seed"], job["model"]) == ("done", 7, "small-8bit")
    [track] = client.get("/api/tracks").json()
    url = f"/api/tracks/{track['id']}"
    samples, rate = sf.read(io.BytesIO(client.get(f"{url}/audio").content))
    assert (len(samples), rate) == (32_000, 32_000)
    assert abs(samples).max() == pytest.approx(0.99, abs=0.001)  # too-loud audio is turned down
    assert client.delete(url).status_code == 204
    assert client.get(f"{url}/audio").status_code == 404


@pytest.mark.parametrize(
    "settings",
    [
        {"prompt": " "},
        {"prompt": "x" * 501},
        {"prompt": "x", "seconds": 31},
        {"prompt": "x", "seed": -1},
        {"prompt": "x", "guidance": 11},
        {"prompt": "x", "temperature": 0},
    ],
)
def test_rejects_bad_settings(client, ready, settings):
    assert client.post("/api/jobs", json=settings).status_code == 422


def test_needs_a_model(client):
    response = client.post("/api/jobs", json={"prompt": "x"})
    assert response.status_code == 422
    assert "No music model is ready" in response.json()["detail"]


def test_failure_is_reported_and_dismissed(client, ready):
    job = make(client, "explode")
    assert (job["status"], job["error"]) == ("failed", "RuntimeError: boom")
    assert make(client)["status"] == "done"  # the queue keeps working
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def test_cancel_and_busy_model(client, ready):
    job = client.post("/api/jobs", json={"prompt": "slow", "seconds": 1}).json()
    assert client.delete("/api/models/small-8bit").status_code == 409
    assert client.post("/api/models/unmount").status_code == 409
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 204
    assert queue.wait(job["id"], 5).status == "cancelled"
    assert client.get("/api/tracks").json() == []


def test_models(client, ready):
    data = client.get("/api/models").json()
    assert data["active"] == "small-8bit"
    commercial = {m["id"] for m in data["models"] if m["license"]["commercial"]}
    assert commercial == {"magenta-small", "stable-audio-small"}
    assert client.put("/api/models/active", json={"id": "small-4bit"}).status_code == 409
    assert client.put("/api/models/active", json={"id": "nope"}).status_code == 409


def test_status_counts_servers_started_by_clients(client, monkeypatch):
    monkeypatch.setattr(
        system, "_client_processes", lambda: [(-1, 5.0, 100, 50.0), (-2, 6.0, 200, 30.0)]
    )
    monkeypatch.setattr(system.os, "cpu_count", lambda: 8)
    status = client.get("/api/status").json()
    assert (status["client_processes"], status["client_memory"]) == (2, 300)
    assert status["client_cpu"] == 10
    assert status["clients"] == ["MCP", "MCP"]  # neither has said its name
    first = {"pid": -1, "name": "MCP", "started": 5.0, "memory": 100}
    assert status["servers"][0] == first


def test_dashboard(client, ready):
    status = client.get("/api/status").json()
    assert status["mcp_enabled"] is False
    assert status["app_memory"] > 0
    assert client.get("/api/logs").status_code == 200
    guide = client.get("/api/prompt-guide").text
    assert "MusicGen Small 8-bit" in guide
    assert "Default 10." in guide
    assert "{model}" not in guide


@pytest.mark.parametrize("model_id", catalog.MODELS)
def test_every_model_has_a_guide(client, model_id):
    guide = client.get("/api/prompt-guide", params={"model": model_id}).text
    assert catalog.MODELS[model_id]["name"] in guide
    assert not re.search(r"\{\w+\}", guide), "a placeholder was not filled in"
    assert ("Drums are a switch" in guide) == (model_id == "magenta-small")


def test_guide_follows_the_model_in_use(client, ready, monkeypatch):
    monkeypatch.setattr(catalog, "active", lambda: "magenta-small")
    assert "Drums are a switch" in client.get("/api/prompt-guide").text
    assert client.get("/api/prompt-guide", params={"model": "nope"}).status_code == 404


def test_mcp_switch(client):
    assert client.post("/mcp", json={}).status_code == 503
    client.put("/api/mcp", json={"enabled": True})
    assert client.post("/mcp", json={}).status_code != 503


@pytest.mark.parametrize(
    ("command", "folder", "ours"),
    [
        (["python", str(system.ROOT / "main.py"), "mcp"], "/", True),
        (["python", "main.py", "mcp"], system.ROOT, True),
        (["python", "main.py", "mcp"], "/", False),
        (["python", str(system.ROOT / "main.py"), "web"], system.ROOT, False),
        (None, "/", False),
    ],
)
def test_finds_servers_that_clients_started(command, folder, ours):
    process = SimpleNamespace(info={"cmdline": command}, cwd=lambda: str(folder))
    assert system._is_our_server(process) is ours


def test_connection_details_suit_any_client(client):
    status = client.get("/api/status").json()
    assert status["mcp_url"].endswith("/mcp")
    assert status["mcp_config"]["mcpServers"]["musicgen"]["args"][-1] == "mcp"


def test_config_has_the_version_and_defaults(client):
    config = client.get("/api/config").json()
    version = tomllib.loads((system.ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert (config["version"], config["default_seconds"]) == (version, 10)


def test_every_page_in_the_menu_exists(client):
    page = client.get("/").text
    for name in set(re.findall(r'href="#([a-z]+)"', page)):
        assert f'id="{name}-page"' in page, name


def test_stops_only_servers_of_this_app(client, monkeypatch):
    command = [sys.executable, "-c", "import time; time.sleep(60)"]
    other = subprocess.Popen(command)
    try:
        assert client.delete(f"/api/mcp/servers/{other.pid}").status_code == 404
        assert other.poll() is None, "a process of something else must keep running"
        monkeypatch.setattr(system, "_is_our_server", lambda process: process.pid == other.pid)
        assert client.delete(f"/api/mcp/servers/{other.pid}").status_code == 204
        assert other.wait(5) is not None
        assert client.delete(f"/api/mcp/servers/{other.pid}").status_code == 404
    finally:
        other.kill()
