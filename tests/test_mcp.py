import asyncio

from server import mcp_server


def test_tools():
    tools = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert tools == {"generate_music", "check_music", "list_music", "list_models", "prompt_guide"}


def test_generate_and_check(ready):
    job = asyncio.run(mcp_server.generate_music("calm piano", seconds=1))
    assert job["status"] == "done"
    assert asyncio.run(mcp_server.check_music(job["id"]))["path"] == job["path"]
    assert [track["id"] for track in mcp_server.list_music()] == [job["id"]]


def test_list_models(ready):
    models = {model["id"]: model for model in mcp_server.list_models()}
    assert models["small-8bit"]["in_use"]
    assert models["magenta-small"]["license"]["commercial"]
