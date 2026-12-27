"""One log file shared by the web app and the MCP server."""

import logging

from .config import DATA_DIR

LOG_FILE = DATA_DIR / "music.log"
log = logging.getLogger("music_studio")
log.addHandler(logging.NullHandler())


def setup_logging(source: str) -> None:
    """Write to the shared log file. source names the process: web or mcp."""
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 1_000_000:
        LOG_FILE.replace(LOG_FILE.with_suffix(".old.log"))
    handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter(f"%(asctime)s [{source}] %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def read_log(lines: int = 200) -> str:
    if not LOG_FILE.exists():
        return ""
    with open(LOG_FILE, "rb") as f:
        f.seek(max(0, LOG_FILE.stat().st_size - 100_000))
        return "\n".join(f.read().decode("utf-8", "replace").splitlines()[-lines:])
