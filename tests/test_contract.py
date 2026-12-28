"""The tools that MCP clients see must not change by accident: clients and prompts rely on them."""

import asyncio
import json
from pathlib import Path

from server import mcp_server

SNAPSHOT = Path(__file__).parent / "snapshots" / "mcp_tools.json"


def test_tool_names_and_arguments_are_unchanged():
    tools = asyncio.run(mcp_server.mcp.list_tools())
    now = {tool.name: tool.inputSchema for tool in tools}
    # For an intended change, update the snapshot file in the same commit.
    assert now == json.loads(SNAPSHOT.read_text("utf-8"))
