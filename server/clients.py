"""The names of connected MCP clients, for the dashboard and the log."""

import time
from contextvars import ContextVar
from typing import Any

FALLBACK = "MCP"  # for a client that has not said its name
RECENT_SECONDS = 300
MAX_NAME = 40

# Who the current tool call is for.
current: ContextVar[str | None] = ContextVar("client", default=None)
_seen: dict[str, float] = {}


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


def seen(name: str) -> None:
    """Note that this client is using the studio."""
    _seen[name] = time.monotonic()


def recent() -> list[str]:
    """Clients that used the studio in the last few minutes."""
    now = time.monotonic()
    return [name for name, last in _seen.items() if now - last < RECENT_SECONDS]
