import asyncio
import os
from types import SimpleNamespace

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect
from mcp.types import Implementation

from server import clients, mcp_server
from server.jobs import queue


@pytest.fixture(autouse=True)
def forget(monkeypatch):
    monkeypatch.setattr(clients, "_seen", {})
    monkeypatch.setattr(clients, "_shared", None)
    yield
    for file in clients.FOLDER.glob("*.json"):
        file.unlink()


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
            assert clients.recent() == ["Some Editor"]
            await client.call_tool("generate_music", {"prompt": "calm piano", "seconds": 1})

    asyncio.run(use())
    [job] = queue.jobs.values()
    assert job["client"] == "Some Editor"


def test_names_of_other_processes():
    clients.share("Some Editor")
    (clients.FOLDER / "999999999.json").write_text("{}")  # a process that has ended
    assert clients.names([os.getpid(), 999999998]) == ["Some Editor", "MCP"]
    assert not (clients.FOLDER / "999999999.json").exists()


def test_web_jobs_have_no_client(ready):
    assert queue.submit("calm piano", 1)["client"] is None


def test_a_client_that_left_is_forgotten(monkeypatch):
    clients.seen("Some Editor")
    monkeypatch.setattr(clients, "RECENT_SECONDS", 0)
    assert clients.recent() == []


@pytest.mark.parametrize(
    ("program", "shown"),
    [("some-editor", "Some Editor"), ("Editor.exe", "Editor"), ("zsh", "MCP"), ("node", "MCP")],
)
def test_unnamed_client_is_called_after_its_program(monkeypatch, program, shown):
    parent = SimpleNamespace(name=lambda: program)
    monkeypatch.setattr(
        clients.psutil, "Process", lambda pid: SimpleNamespace(parent=lambda: parent)
    )
    assert clients._starter(1) == shown
