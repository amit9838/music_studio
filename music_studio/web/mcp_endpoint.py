"""Serves the MCP tools at /mcp, with an on/off switch."""
from starlette.responses import JSONResponse

from ..config import WEB
from ..mcp_server import mcp

MCP_URL = f"http://{WEB['host']}:{WEB['port']}/mcp"
routes = mcp.streamable_http_app().routes


class McpSwitch:
    """Refuses /mcp requests while the MCP server is stopped."""

    enabled = WEB["start_mcp"]

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp" and not McpSwitch.enabled:
            return await JSONResponse(
                {"error": "The MCP server is stopped. Start it from the dashboard."}, 503
            )(scope, receive, send)
        await self.app(scope, receive, send)
