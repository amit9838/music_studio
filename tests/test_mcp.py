import asyncio
import sys

import pytest
from conftest import install
from mcp.server.fastmcp.exceptions import ToolError
from mcp.shared.memory import create_connected_server_and_client_session as connect

from server import logs, mcp_server
from server.jobs import queue
from server.model import catalog


def test_tools():
    tools = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert tools == {
        "generate_music",
        "check_music",
        "list_music",
        "list_models",
        "prompt_guide",
        "compose_music",
        "list_instruments",
    }


def test_generate_and_check(ready):
    job = asyncio.run(mcp_server.generate_music("calm piano", seconds=1))
    assert job["status"] == "done"
    assert asyncio.run(mcp_server.check_music(job["id"]))["path"] == job["path"]
    assert [track["id"] for track in asyncio.run(mcp_server.list_music())] == [job["id"]]


def test_list_models(ready):
    models = {model["id"]: model for model in mcp_server.list_models()}
    assert models["small-8bit"]["in_use"]
    assert models["magenta-small"]["license"]["commercial"]


@pytest.fixture
def written(monkeypatch, tmp_path):
    monkeypatch.setattr(logs, "LOG_FILE", tmp_path / "music.log")
    before = logs.log.handlers[:]
    logs.setup_logging("web")
    yield logs.read_log
    for handler in set(logs.log.handlers) - set(before):
        logs.log.removeHandler(handler)
        handler.close()


def test_tool_calls_are_logged(ready, written):
    asyncio.run(mcp_server.mcp.call_tool("generate_music", {"prompt": "calm piano", "seconds": 1}))
    lines = written().splitlines()
    for text in (
        "Tool call: generate_music(prompt='calm piano'",
        "queued",
        "generating",
        "done in",
    ):
        assert any("[mcp]" in line and text in line for line in lines), text
    assert "Tool replied: generate_music" in written()


def test_failed_tool_calls_are_logged(ready, written):
    with pytest.raises(ToolError):
        asyncio.run(mcp_server.mcp.call_tool("generate_music", {"prompt": "x", "seconds": 999}))
    assert "[mcp] ERROR Tool failed: generate_music" in written()
    assert "seconds must be between 1 and 30" in written()


def test_web_jobs_keep_their_own_label(ready, written):
    queue.wait(queue.submit("calm piano", 1).id, 5)
    assert "[web] INFO" in written()
    assert "[mcp]" not in written()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot replace an open file")
def test_log_continues_after_the_file_is_replaced(written):
    logs.log.info("first")
    logs.LOG_FILE.replace(logs.LOG_FILE.with_suffix(".old.log"))
    logs.log.info("second")
    assert "second" in written()


def test_log_shows_1000_lines_and_can_be_cleared(client, written):
    for number in range(1100):
        logs.log.info("line %s", number)
    lines = client.get("/api/logs").text.splitlines()
    assert (len(lines), lines[-1][-8:]) == (1000, "ine 1099")
    old = logs.LOG_FILE.with_suffix(".old.log")
    old.write_text("older")
    assert client.delete("/api/logs").status_code == 204
    assert client.get("/api/logs").text == ""
    assert not old.exists()
    logs.log.info("after")
    assert written().endswith("after")
    assert len(written().splitlines()) == 1


def test_model_can_be_chosen_for_one_clip(ready, monkeypatch):
    monkeypatch.setitem(catalog.MODELS["magenta-small"], "libraries", {})
    install("magenta-small")
    chosen = asyncio.run(mcp_server.generate_music("trap beat", 1, model="magenta-small"))
    assert (chosen["status"], chosen["model"]) == ("done", "magenta-small")
    assert catalog.active() == "small-8bit"
    assert asyncio.run(mcp_server.generate_music("calm piano", 1))["model"] == "small-8bit"
    assert "Drums are a switch" in mcp_server.prompt_guide("magenta-small")


@pytest.mark.parametrize(
    ("model", "reason"), [("nope", "Unknown model"), ("small-4bit", "not downloaded")]
)
def test_model_that_cannot_be_used_is_refused(ready, model, reason):
    with pytest.raises(ValueError, match=reason):
        asyncio.run(mcp_server.generate_music("calm piano", 1, model=model))
    assert not queue.jobs


def test_a_log_that_cannot_be_moved_is_kept(monkeypatch, tmp_path):
    file = tmp_path / "music.log"
    file.write_text("x" * 1_000_001)

    def refuse(*_):
        raise PermissionError

    monkeypatch.setattr(logs, "LOG_FILE", file)
    monkeypatch.setattr(type(file), "replace", refuse)
    before = logs.log.handlers[:]
    logs.setup_logging("web")
    for handler in set(logs.log.handlers) - set(before):
        logs.log.removeHandler(handler)
        handler.close()
    assert file.stat().st_size > 1_000_000


def test_progress_is_reported_while_a_clip_is_made(ready, monkeypatch):
    monkeypatch.setattr(mcp_server, "PROGRESS_SECONDS", 0.05)
    seen = []

    async def use():
        async with connect(mcp_server.mcp._mcp_server) as client:

            async def note(progress, total, message):
                seen.append((progress, total, message))

            arguments = {"prompt": "slow piano", "seconds": 1}
            return await client.call_tool("generate_music", arguments, progress_callback=note)

    result = asyncio.run(use())
    assert result.structuredContent["status"] == "done"
    assert seen, "no progress was reported"
    assert all(total == 100 and 0 <= done <= 100 for done, total, _ in seen)
    done = [progress for progress, *_ in seen]
    assert done == sorted(set(done)), "each report must be higher than the last"
    assert {message for *_, message in seen} <= {"Waiting", "Generating"}


def test_a_long_clip_returns_an_id_to_check_later(ready, monkeypatch):
    monkeypatch.setattr(mcp_server, "WAIT_SECONDS", 0.05)
    job = asyncio.run(mcp_server.generate_music("slow piano", 1))
    assert job["status"] in ("queued", "running")
    assert "check_music" in job["next"]
    monkeypatch.setattr(mcp_server, "WAIT_SECONDS", 5)
    assert asyncio.run(mcp_server.check_music(job["id"]))["status"] == "done"


def test_tools_say_whether_they_change_anything():
    tools = {tool.name: tool for tool in asyncio.run(mcp_server.mcp.list_tools())}
    makers = {name for name, tool in tools.items() if not tool.annotations.readOnlyHint}
    assert makers == {"generate_music", "compose_music"}
    assert all(tool.annotations.openWorldHint is False for tool in tools.values())


def test_unknown_id_is_explained():
    with pytest.raises(ValueError, match="Use list_music"):
        asyncio.run(mcp_server.check_music("nope"))
