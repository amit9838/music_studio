"""The web app itself: the page and its files, the host check, and the track files."""

import io
import re

import pytest
import soundfile as sf
from conftest import call

from server.config import VERSION
from server.jobs import queue
from server.web.app import STATIC_DIR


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


def test_every_page_in_the_menu_exists():
    pages = re.search(r"const PAGES = \[([^\]]+)\]", (STATIC_DIR / "app.js").read_text("utf-8"))[1]
    sidebar = (STATIC_DIR / "pages" / "sidebar.js").read_text("utf-8")
    links = re.search(r"const LINKS = (.+);", sidebar)[1]
    for name in re.findall(r"\['([a-z]+)'", links):
        assert f"'{name}'" in pages, name


def test_page_never_writes_markup():
    for module in STATIC_DIR.rglob("*.js"):
        if "vendor" not in module.parts:
            text = module.read_text("utf-8")
            assert "innerHTML" not in text, module.name  # prompts are untrusted text


def test_rejects_other_hosts(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_old_api_is_gone(client):
    assert client.get("/api/tracks").status_code == 404
    assert client.get("/docs").status_code == 404


def test_health_names_the_app_and_version(client):
    assert client.get("/health").json() == {"app": "music-studio", "version": VERSION}


def test_audio_plays_downloads_and_goes_with_the_track(client, ready):
    job = call(client, "queue_music", prompt="calm piano", seconds=1)
    queue.wait(job["id"], 10)
    url = f"/tracks/{job['id']}/audio"
    played = client.get(url)
    samples, rate = sf.read(io.BytesIO(played.content))
    assert (len(samples), rate) == (32_000, 32_000)
    assert abs(samples).max() == pytest.approx(0.99, abs=0.001)  # too-loud audio is turned down
    assert played.headers["content-disposition"].startswith("inline")
    saved = client.get(url, params={"download": True}).headers["content-disposition"]
    assert saved.startswith("attachment") and saved.endswith('.wav"')
    assert client.get(f"/tracks/{job['id']}/midi").status_code == 404  # only written pieces
    call(client, "delete_tracks", ids=[job["id"]])
    assert client.get(url).status_code == 404
