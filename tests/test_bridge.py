import json

import httpx
import pytest
from conftest import call

from server import bridge, clients
from server.config import VERSION
from server.web.mcp_endpoint import McpSwitch

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "some-editor", "version": "1"},
    },
}


@pytest.fixture
def talk(client):
    """Send messages through a bridge to the app, and collect what the client would read."""
    replies, stops = [], []
    link = bridge.Bridge(
        client, "http://127.0.0.1:8000/mcp", replies.append, on_stop=lambda: stops.append(True)
    )

    def send(message):
        replies.clear()
        link.handle(json.dumps(message))
        return [json.loads(reply) for reply in replies]

    send.stops = stops
    yield send
    link.close()


def connect(send):
    [reply] = send(INIT)
    assert reply["result"]["serverInfo"]["name"] == "musicgen"
    assert send({"jsonrpc": "2.0", "method": "notifications/initialized"}) == []


def test_forwards_requests_and_replies(talk, ready):
    connect(talk)
    [listed] = talk({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert "generate_music" in {tool["name"] for tool in listed["result"]["tools"]}
    call = {"name": "generate_music", "arguments": {"prompt": "calm piano", "seconds": 1}}
    [made] = talk({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": call})
    assert made["id"] == 3
    assert json.loads(made["result"]["content"][0]["text"])["status"] == "done"
    names = [client["name"] for client in clients.recent()]
    assert "Some Editor" in names  # the client's own name reaches the studio


def test_a_stopped_endpoint_is_explained(talk):
    McpSwitch.enabled = False
    [reply] = talk(INIT)
    assert reply["id"] == 1
    assert "The MCP server is stopped" in reply["error"]["message"]


def test_a_studio_that_went_away_is_explained():
    replies = []
    with httpx.Client() as http:
        link = bridge.Bridge(http, "http://127.0.0.1:9/mcp", replies.append)
        link.handle(json.dumps(INIT))
        link.handle('{"jsonrpc": "2.0", "method": "notifications/initialized"}')
        link.handle("not json")
    [reply] = [json.loads(text) for text in replies]  # only the request gets an answer
    assert "Music Studio stopped responding" in reply["error"]["message"]


def answering(**routes):
    """A client whose requests get the given replies, by path."""

    def handler(request):
        found = routes.get(request.url.path)
        if isinstance(found, Exception):
            raise found
        return httpx.Response(200, json=found) if isinstance(found, dict) else found()

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_running_studio_is_used():
    started = []
    http = answering(**{"/health": {"app": bridge.APP, "version": VERSION}})
    bridge.ensure_studio(http, start=lambda: started.append(True))
    assert not started


def test_a_missing_studio_is_started(monkeypatch):
    monkeypatch.setattr(bridge.time, "sleep", lambda _: None)
    started = []
    health = {"app": bridge.APP, "version": VERSION}

    def reply():
        if not started:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json=health)

    bridge.ensure_studio(answering(**{"/health": reply}), start=lambda: started.append(True))
    assert started == [True]


def test_a_studio_that_never_starts_is_reported(monkeypatch):
    monkeypatch.setattr(bridge, "START_SECONDS", 0)
    http = answering(**{"/health": httpx.ConnectError("refused")})
    with pytest.raises(SystemExit, match="did not start"):
        bridge.ensure_studio(http, start=lambda: None)


@pytest.mark.parametrize(
    ("health", "problem"),
    [
        ({"app": "something-else"}, "Another program uses"),
        (lambda: httpx.Response(200, text="<html>"), "Another program uses"),
        ({"app": bridge.APP, "version": "0.0.1"}, "Restart the web app"),
    ],
)
def test_a_wrong_program_or_version_is_refused(health, problem):
    with pytest.raises(SystemExit, match=problem):
        bridge.ensure_studio(answering(**{"/health": health}), start=lambda: None)


def test_a_connection_the_user_stopped_ends_the_bridge(talk, client):
    connect(talk)
    talk({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    [connection] = call(client, "studio_status")["mcp"]["clients"]
    call(client, "stop_client", id=connection["id"])
    [reply] = talk({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert reply["error"]["message"] == bridge.STOPPED
    assert talk.stops == [True]
