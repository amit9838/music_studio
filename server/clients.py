"""The names of connected MCP clients, for the dashboard.

A server that a client started itself keeps its client's name in a small file, which the web
app reads. The web app remembers the clients of its own server while they are active.
"""

import json
import os
import time
from collections.abc import Iterable
from contextvars import ContextVar
from typing import Any

import psutil

from .config import DATA_DIR
from .logs import log

FOLDER = DATA_DIR / "clients"
FALLBACK = "MCP"  # for a client that has not said its name
RECENT_SECONDS = 300
MAX_NAME = 40
# Programs that only pass a command on, so their names say nothing about the client.
_LAUNCHERS = {"bash", "bun", "cmd", "env", "fish", "init", "launchd", "node", "npx", "powershell"}
_LAUNCHERS |= {"pwsh", "python", "python3", "sh", "systemd", "uv", "uvx", "zsh"}

# Who the current tool call is for.
current: ContextVar[str | None] = ContextVar("client", default=None)
_seen: dict[str, float] = {}
_shared: str | None = None


def _tidy(name: str) -> str:
    """Make untrusted text safe to show, and a technical name such as some-editor readable."""
    name = " ".join("".join(c if c.isprintable() else " " for c in name).split())
    if name == name.lower() and " " not in name:
        name = " ".join(part.capitalize() for part in name.replace("_", "-").split("-") if part)
    return name[:MAX_NAME]


def _starter(pid: int) -> str:
    """The program that started a server, for a client that has not said its name."""
    try:
        parent = psutil.Process(pid).parent()
        program = parent.name().removesuffix(".exe") if parent else ""
    except (ValueError, psutil.Error):
        return FALLBACK
    return FALLBACK if program.lower() in _LAUNCHERS else _tidy(program) or FALLBACK


def name_of(session: Any) -> str:
    """The name that a client gave when it connected. It is untrusted text."""
    info = getattr(getattr(session, "client_params", None), "clientInfo", None)
    name = getattr(info, "title", None) or getattr(info, "name", None) or ""
    return _tidy(name) or FALLBACK


def seen(name: str) -> None:
    """Note that this client is using the server in this process."""
    _seen[name] = time.monotonic()


def recent() -> list[str]:
    """Clients that used the server in this process in the last few minutes."""
    now = time.monotonic()
    return [name for name, last in _seen.items() if now - last < RECENT_SECONDS]


def share(name: str) -> None:
    """Tell the web app who started this process. A problem here must never stop a tool."""
    global _shared
    if name == _shared:
        return
    try:
        FOLDER.mkdir(exist_ok=True)
        file = FOLDER / f"{os.getpid()}.json"
        draft = file.with_suffix(".tmp")
        started = psutil.Process().create_time()
        draft.write_text(json.dumps({"started": started, "name": name}), "utf-8")
        draft.replace(file)  # readers never see a half-written file
        _shared = name
    except OSError as exc:
        log.warning("Could not share the client's name with the dashboard: %s", exc)


def names(pids: Iterable[int]) -> list[str]:
    """The client of each of these server processes."""
    found = []
    for pid in pids:
        try:
            data = json.loads((FOLDER / f"{pid}.json").read_text("utf-8"))
            same = psutil.Process(pid).create_time() == data["started"]
            name = data["name"] if same else FALLBACK
        except (OSError, ValueError, KeyError, psutil.Error):
            name = FALLBACK
        found.append(_starter(pid) if name == FALLBACK else name)
    for file in FOLDER.glob("*.json"):
        if file.stem.isdigit() and not psutil.pid_exists(int(file.stem)):
            try:
                file.unlink(missing_ok=True)
            except OSError:
                continue  # it is in use, so leave it for next time
    return found
