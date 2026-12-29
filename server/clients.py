"""The connected MCP clients, for the dashboard and the log.

Each connection is known by its MCP session id. Without one, as in the tests, by its name.
"""

import time
from contextvars import ContextVar
from typing import Any

FALLBACK = "MCP"  # for a client that has not said its name
RECENT_SECONDS = 300
MAX_NAME = 40

# Who the current tool call is for: the client's name, and its connection.
current: ContextVar[str | None] = ContextVar("client", default=None)
connection: ContextVar[str | None] = ContextVar("connection", default=None)
_seen: dict[str, tuple[str, float]] = {}  # connection: (name, last use)


def _tidy(name: str) -> str:
    """Make untrusted text safe to show, and a technical name such as some-editor readable."""
    name = " ".join("".join(c if c.isprintable() else " " for c in name).split())
    if name == name.lower() and " " not in name:
        name = " ".join(part.capitalize() for part in name.replace("_", "-").split("-") if part)
    return name[:MAX_NAME]


def name_of(session: Any) -> str:
    """The name that a client gave when it connected. It is untrusted text."""
    info = getattr(getattr(session, "client_params", None), "clientInfo", None)
    name = getattr(info, "title", None) or getattr(info, "name", None) or ""
    return _tidy(name) or FALLBACK


def seen(name: str, session_id: str | None = None) -> str:
    """Note that this client is using the studio. Returns the id of its connection."""
    key = session_id or name
    _seen[key] = (name, time.monotonic())
    return key


def recent() -> list[dict[str, str]]:
    """Connections used in the last few minutes, as {"id", "name"}, oldest first."""
    now = time.monotonic()
    return [
        {"id": key, "name": name}
        for key, (name, last) in list(_seen.items())
        if now - last < RECENT_SECONDS
    ]


def forget(key: str) -> None:
    _seen.pop(key, None)
