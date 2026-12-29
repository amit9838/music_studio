"""Serves the MCP tools at /mcp, with an on/off switch."""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from ..bridge import STOPPED, STOPPED_HEADER
from ..config import WEB
from ..mcp_server import mcp

MCP_URL = f"{WEB.url}/mcp"
routes = mcp.streamable_http_app().routes
_stopped: set[str] = set()  # sessions that the user ended, until the studio restarts


class McpSwitch:
    """Refuses /mcp requests while the MCP server is stopped, and from clients the user stopped."""

    enabled = WEB.start_mcp

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        is_mcp = scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp"
        if is_mcp and not McpSwitch.enabled:
            message = "The MCP server is stopped. Start it from the dashboard."
            await JSONResponse({"error": message}, 503)(scope, receive, send)
        elif is_mcp and Headers(scope=scope).get("mcp-session-id") in _stopped:
            refusal = JSONResponse({"error": STOPPED}, 404, {STOPPED_HEADER: "true"})
            await refusal(scope, receive, send)
        else:
            await self.app(scope, receive, send)


# The SDK has no public way to list or end sessions, so these two use its session manager's
# own records. tests/test_page.py fails if a newer SDK changes them.
def is_open(session_id: str) -> bool:
    """Whether this MCP session is still connected."""
    return session_id in mcp.session_manager._server_instances


async def disconnect(session_id: str) -> bool:
    """End an MCP session. Its next request is answered 404. False if it had already ended."""
    manager = mcp.session_manager
    transport = manager._server_instances.get(session_id)
    if transport is None:
        return False
    _stopped.add(session_id)
    await manager._discard_session(session_id, transport)
    return True
