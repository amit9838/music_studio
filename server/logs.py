"""One log file shared by the web app and the MCP server."""

import contextlib
import logging
import logging.handlers
import os
import sys
from contextvars import ContextVar

from .config import DATA_DIR

LOG_FILE = DATA_DIR / "music.log"
log = logging.getLogger("music_studio")
log.addHandler(logging.NullHandler())
# Who the current work is for, if not the process itself: the web app also serves MCP.
source: ContextVar[str | None] = ContextVar("source", default=None)


def setup_logging(process: str) -> None:
    """Write to the shared log file. process names this one: web or mcp."""

    def add_source(record: logging.LogRecord) -> bool:
        record.source = source.get() or process
        return True

    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 1_000_000:
        # Windows refuses while another process has the file open. Then keep using it.
        with contextlib.suppress(PermissionError):
            LOG_FILE.replace(LOG_FILE.with_suffix(".old.log"))
    # Follows the file when the other process starts a new one, which Windows does not allow.
    windows = sys.platform == "win32"
    kind = logging.FileHandler if windows else logging.handlers.WatchedFileHandler
    handler = kind(LOG_FILE, encoding="utf-8")
    handler.addFilter(add_source)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(source)s] %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def read_log(lines: int = 1000) -> str:
    """The newest lines, oldest first."""
    if not LOG_FILE.exists():
        return ""
    with open(LOG_FILE, "rb") as f:
        f.seek(max(0, LOG_FILE.stat().st_size - 1_000_000))
        return "\n".join(f.read().decode("utf-8", "replace").splitlines()[-lines:])


def clear_log() -> None:
    """Empty the log. Other processes can keep writing to the same file."""
    LOG_FILE.with_suffix(".old.log").unlink(missing_ok=True)
    if LOG_FILE.exists():
        os.truncate(LOG_FILE, 0)
