import io
import re
import tomllib

import pytest
import soundfile as sf

from server.jobs import queue
from server.model import catalog
from server.web import system
from server.web.app import STATIC_DIR


def make(client, prompt="calm piano", **settings):
    response = client.post("/api/jobs", json={"prompt": prompt, "seconds": 1, **settings})
    assert response.status_code == 202, response.text
    return queue.wait(response.json()["id"], 10).public()


def test_page_and_assets(client):
    page = client.get("/").text
    assert "/static/app.js" in page
    assert '"preact": "/static/vendor/preact.js"' in page  # the import map
    modules = [p.relative_to(STATIC_DIR).as_posix() for p in STATIC_DIR.rglob("*.js")]
    assert {"app.js", "lib/mcp.js", "pages/models.js", "vendor/preact.js"} <= set(modules)
    for name in [*modules, "style.css"]:
        response = client.get(f"/static/{name}")
        assert response.status_code == 200, name
        assert response.headers["cache-control"] == "no-cache"


def test_every_module_import_exists():
    for module in STATIC_DIR.rglob("*.js"):
        for target in re.findall(r"from '(\.{1,2}/[^']+)'", module.read_text("utf-8")):
            assert (module.parent / target).resolve().is_file(), f"{module.name} imports {target}"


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


def test_dashboard(client, ready):
    status = client.get("/api/status").json()
    assert status["mcp_enabled"] is True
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
    client.put("/api/mcp", json={"enabled": False})
    assert client.post("/mcp", json={}).status_code == 503
    client.put("/api/mcp", json={"enabled": True})
    assert client.post("/mcp", json={}).status_code != 503


def test_health_names_the_app_and_version(client):
    assert client.get("/health").json() == {"app": "music-studio", "version": system.VERSION}


def test_connection_details_suit_any_client(client):
    status = client.get("/api/status").json()
    assert status["mcp_url"].endswith("/mcp")
    assert status["mcp_config"]["mcpServers"]["musicgen"]["args"][-1] == "mcp"


def test_config_has_the_version_and_defaults(client):
    config = client.get("/api/config").json()
    version = tomllib.loads((system.ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert (config["version"], config["default_seconds"]) == (version, 10)


def test_every_page_in_the_menu_exists():
    pages = re.search(r"const PAGES = \[([^\]]+)\]", (STATIC_DIR / "app.js").read_text("utf-8"))[1]
    sidebar = (STATIC_DIR / "pages" / "sidebar.js").read_text("utf-8")
    links = re.search(r"const LINKS = (.+);", sidebar)[1]
    for name in re.findall(r"\['([a-z]+)'", links):
        assert f"'{name}'" in pages, name
