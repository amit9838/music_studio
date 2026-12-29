"""The page's MCP endpoint, called over HTTP the way the page's mcp.js calls it."""

import asyncio
import re

import pytest
from conftest import PAGE_HEADERS as HEADERS
from conftest import ToolFailed, call, wait_for

from server import clients, mcp_server
from server.bridge import STOPPED_HEADER
from server.config import AUDIO_DIR
from server.jobs import queue
from server.model import catalog
from server.web import page_mcp


def make(client, prompt="calm piano", **settings):
    job = call(client, "queue_music", prompt=prompt, seconds=1, **settings)
    return queue.wait(job["id"], 10).public()


def test_page_tools_are_not_offered_to_ai_clients():
    public = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    page = {tool.name for tool in asyncio.run(page_mcp.page.list_tools())}
    assert {"delete_tracks", "delete_model", "download_model", "clear_logs"} <= page
    assert not page & public


def test_other_sites_are_refused(client):
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    message["params"] = {"name": "clear_logs", "arguments": {}}
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "http://localhost:3000"}):
        reply = client.post(page_mcp.PATH, json=message, headers=HEADERS | headers)
        assert reply.status_code == 403
    as_text = HEADERS | {"Content-Type": "text/plain"}
    reply = client.post(page_mcp.PATH, content="{}", headers=as_text)
    assert reply.status_code == 400  # a form on another site cannot send JSON without asking
    assert call(client, "clear_logs", headers={"Origin": "http://127.0.0.1:8000"}) == {"ok": True}


def test_make_list_and_delete(client, ready):
    job = make(client, seed=7)
    assert (job["status"], job["seed"], job["model"]) == ("done", 7, "small-8bit")
    [track] = call(client, "studio_status")["tracks"]
    assert track["id"] == job["id"]
    assert call(client, "delete_tracks", ids=[track["id"]]) == {"ok": True}
    assert call(client, "studio_status")["tracks"] == []
    with pytest.raises(ToolFailed, match="No track has the id"):
        call(client, "delete_tracks", ids=[track["id"]])


def test_delete_several_tracks(client, ready):
    first, second, third, kept = (make(client, seed=seed)["id"] for seed in range(4))
    assert call(client, "delete_tracks", ids=[first, second, first]) == {"ok": True}
    with pytest.raises(ToolFailed, match=f"No track has the id {first}. The others were deleted"):
        call(client, "delete_tracks", ids=[first, third])
    with pytest.raises(ToolFailed, match="at least one track"):
        call(client, "delete_tracks", ids=[])
    assert [t["id"] for t in call(client, "studio_status")["tracks"]] == [kept]
    assert [file.stem.endswith(kept) for file in AUDIO_DIR.glob("*.wav")] == [True]


@pytest.mark.parametrize(
    ("settings", "problem"),
    [
        ({"prompt": " "}, "prompt must be 1 to 500 characters"),
        ({"prompt": "x" * 501}, "prompt must be 1 to 500 characters"),
        ({"prompt": "x", "seconds": 31}, "seconds must be between 1 and 30"),
        ({"prompt": "x", "seed": -1}, "seed must be between"),
        ({"prompt": "x", "guidance": 11}, "guidance must be between 1 and 10"),
        ({"prompt": "x", "temperature": 0}, "temperature must be between 0.1 and 2"),
    ],
)
def test_bad_settings_are_explained(client, ready, settings, problem):
    with pytest.raises(ToolFailed, match=problem):
        call(client, "queue_music", **settings)


def test_needs_a_model(client):
    with pytest.raises(ToolFailed, match="No music model is ready"):
        call(client, "queue_music", prompt="x")


def test_failure_is_shown_then_dismissed(client, ready):
    job = make(client, "explode")
    assert (job["status"], job["error"]) == ("failed", "RuntimeError: boom")
    assert make(client)["status"] == "done"  # the queue keeps working
    assert [j["id"] for j in call(client, "studio_status")["jobs"]] == [job["id"]]
    call(client, "remove_job", id=job["id"])
    assert call(client, "studio_status")["jobs"] == []
    with pytest.raises(ToolFailed, match="No unfinished or failed job"):
        call(client, "remove_job", id=job["id"])


def test_cancel_and_busy_model(client, ready):
    job = call(client, "queue_music", prompt="slow", seconds=1)
    with pytest.raises(ToolFailed, match="making a clip"):
        call(client, "delete_model", id="small-8bit")
    with pytest.raises(ToolFailed, match="A clip is being made"):
        call(client, "stop_model")
    call(client, "remove_job", id=job["id"])
    assert queue.wait(job["id"], 5).status == "cancelled"
    assert call(client, "studio_status")["tracks"] == []


def test_models(client, ready):
    models = call(client, "studio_status")["models"]
    assert models["active"] == "small-8bit"
    commercial = {m["id"] for m in models["models"] if m["license"]["commercial"]}
    assert commercial == {"magenta-small", "stable-audio-small"}
    with pytest.raises(ToolFailed, match="not downloaded"):
        call(client, "choose_model", id="small-4bit")
    with pytest.raises(ToolFailed, match="Unknown model"):
        call(client, "choose_model", id="nope")
    with pytest.raises(ToolFailed, match="Unknown model"):
        call(client, "download_model", id="nope")
    call(client, "choose_model", id="small-8bit")
    wait_for(lambda: queue.loaded == "small-8bit")
    call(client, "stop_model")
    wait_for(lambda: queue.loaded is None)


def test_status_has_what_the_page_shows(client, ready):
    status = call(client, "studio_status")
    assert status["version"] == page_mcp.VERSION
    assert status["defaults"]["default_seconds"] == 10
    assert status["system"]["app_memory"] > 0
    assert status["synth"]["total"] > 0
    assert status["mcp"]["enabled"] is True
    assert status["mcp"]["url"].endswith("/mcp")
    assert status["mcp"]["config"]["mcpServers"]["musicgen"]["args"][-1] == "mcp"


def test_mcp_switch_spares_the_page(client):
    call(client, "set_mcp", enabled=False)
    assert client.post("/mcp", json={}).status_code == 503
    assert call(client, "studio_status")["mcp"]["enabled"] is False  # the page still works
    call(client, "set_mcp", enabled=True)
    assert client.post("/mcp", json={}).status_code != 503


def test_guide_of_the_model_in_use(client, ready, monkeypatch):
    text = call(client, "model_guide")["text"]
    assert "MusicGen Small 8-bit" in text
    assert "Default 10." in text
    monkeypatch.setattr(catalog, "active", lambda: "magenta-small")
    assert "Drums are a switch" in call(client, "model_guide")["text"]
    with pytest.raises(ToolFailed, match="Unknown model"):
        call(client, "model_guide", id="nope")


@pytest.mark.parametrize("model_id", catalog.MODELS)
def test_every_model_has_a_guide(client, model_id):
    text = call(client, "model_guide", id=model_id)["text"]
    assert catalog.MODELS[model_id]["name"] in text
    assert not re.search(r"\{\w+\}", text), "a placeholder was not filled in"
    assert ("Drums are a switch" in text) == (model_id == "magenta-small")


def open_session(client, name):
    """Connect to /mcp as an AI client would, and return the session id."""
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize"}
    hello["params"] = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": name, "version": "1"},
    }
    session = client.post("/mcp", json=hello, headers=HEADERS).headers["mcp-session-id"]
    headers = HEADERS | {"Mcp-Session-Id": session}
    client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=headers
    )
    client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=headers)
    return session


def test_a_client_can_be_stopped(client, ready):
    session = open_session(client, "some-editor")
    [shown] = call(client, "studio_status")["mcp"]["clients"]
    assert shown == {"id": session, "name": "Some Editor", "working": False}
    token = clients.connection.set(session)
    job = queue.submit("slow piano", 1)
    clients.connection.reset(token)
    wait_for(lambda: job.status == "running")
    assert call(client, "studio_status")["mcp"]["clients"][0]["working"] is True
    call(client, "stop_client", id=session)
    assert call(client, "studio_status")["mcp"]["clients"] == []
    listed = {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}
    gone = client.post("/mcp", json=listed, headers=HEADERS | {"Mcp-Session-Id": session})
    assert gone.status_code == 404  # its next request is refused
    assert STOPPED_HEADER in gone.headers  # and told that the user did it
    assert queue.wait(job.id, 5).status == "done"  # its clip is still made
    with pytest.raises(ToolFailed, match="already disconnected"):
        call(client, "stop_client", id=session)
