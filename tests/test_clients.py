import asyncio
from types import SimpleNamespace

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect
from mcp.types import Implementation

from server import clients, mcp_server
from server.jobs import queue


@pytest.fixture(autouse=True)
def forget(monkeypatch):
    monkeypatch.setattr(clients, "_seen", {})


def session(**info):
    return SimpleNamespace(client_params=SimpleNamespace(clientInfo=SimpleNamespace(**info)))


@pytest.mark.parametrize(
    ("given", "shown"),
    [
        (session(name="some-editor", title="Some Editor"), "Some Editor"),
        (session(name="some-editor", title=None), "Some Editor"),
        (session(name="SomeEditor", title=None), "SomeEditor"),
        (session(name="  two\nlines\x1b ", title=None), "two lines"),
        (session(name="X" * 99, title=None), "X" * 40),
        (session(name="", title=None), "MCP"),
        (SimpleNamespace(client_params=None), "MCP"),
    ],
)
def test_client_name(given, shown):
    assert clients.name_of(given) == shown


def test_name_comes_from_the_connection(ready):
    async def use():
        info = Implementation(name="some-editor", version="1")
        async with connect(mcp_server.mcp._mcp_server, client_info=info) as client:
            await client.list_tools()
            assert [c["name"] for c in clients.recent()] == ["Some Editor"]
            await client.call_tool("generate_music", {"prompt": "calm piano", "seconds": 1})

    asyncio.run(use())
    [job] = queue.jobs.values()
    assert job.client == "Some Editor"


def test_web_jobs_have_no_client(ready):
    assert queue.submit("calm piano", 1).client is None


def test_a_client_that_left_is_forgotten(monkeypatch):
    clients.seen("Some Editor")
    monkeypatch.setattr(clients, "RECENT_SECONDS", 0)
    assert clients.recent() == []


def test_each_connection_is_listed_once():
    first = clients.seen("Some Editor", "session-1")
    clients.seen("Some Editor", "session-2")
    clients.seen("Some Editor", "session-1")
    assert [c["id"] for c in clients.recent()] == ["session-1", "session-2"]
    clients.forget(first)
    assert [c["id"] for c in clients.recent()] == ["session-2"]
