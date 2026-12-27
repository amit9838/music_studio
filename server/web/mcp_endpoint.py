"""Serves the MCP tools at /mcp, with an on/off switch."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from ..config import WEB
from ..mcp_server import mcp

MCP_URL = f"{WEB.url}/mcp"
routes = mcp.streamable_http_app().routes


class McpSwitch:
    """Refuses /mcp requests while the MCP server is stopped."""

    enabled = WEB.start_mcp

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        is_mcp = scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp"
        if is_mcp and not McpSwitch.enabled:
            message = "The MCP server is stopped. Start it from the dashboard."
            await JSONResponse({"error": message}, 503)(scope, receive, send)
        else:
            await self.app(scope, receive, send)
