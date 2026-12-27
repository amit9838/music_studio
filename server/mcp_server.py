"""MCP server: generate short instrumental clips locally.

Claude can start it through the top-level mcp_server.py (stdio), or app.py can
serve the same tools at /mcp.
"""

import asyncio

from mcp.server.fastmcp import FastMCP

from . import library
from .jobs import queue
from .logs import log, setup_logging
from .model import catalog
from .prompts import prompt_guide as guide_text

WAIT_SECONDS = 45  # reply before typical MCP client timeouts

mcp = FastMCP("musicgen")


async def _wait(job_id: str) -> dict:
    job = dict(await asyncio.to_thread(queue.wait, job_id, WAIT_SECONDS))
    if job["status"] in ("queued", "running"):
        job["next"] = "Not finished yet. Call check_music with this id."
    return job


@mcp.tool()
async def generate_music(
    prompt: str, seconds: float | None = None, seed: int | None = None
) -> dict:
    """Generate an instrumental music clip from an English text description.

    Cannot produce vocals or lyrics. Prompts work best when they name the genre,
    instruments, mood and tempo. seconds is 1 to 30 (default 10). Reuse a seed to
    repeat a result. Returns the WAV file path, or an id for check_music if still running.
    """
    return await _wait(queue.submit(prompt, seconds, seed)["id"])


@mcp.tool()
async def check_music(id: str) -> dict:
    """Wait for a generate_music job and return its progress or finished file path."""
    if id in queue.jobs:
        return await _wait(id)
    track = library.get_track(id)
    if track:
        return track | {"status": "done"}
    raise ValueError(f"Unknown id {id!r}. Use list_music to see saved tracks.")


@mcp.tool()
def prompt_guide() -> str:
    """Explain what input the model in use takes and how to write good prompts for it."""
    return guide_text()


@mcp.tool()
def list_models() -> list[dict]:
    """List the music models with their skills and licences, and show which one is in use.

    Check license.commercial before making music for commercial use. The user
    downloads and switches models on the Models page of the web UI.
    """
    active = catalog.active()
    return [
        catalog.describe(m) | {"ready": not catalog.problem(m), "in_use": m == active}
        for m in catalog.MODELS
    ]


@mcp.tool()
def list_music() -> list[dict]:
    """List saved tracks, newest first, including ones made in the web UI."""
    return library.list_tracks()


def main() -> None:
    setup_logging("mcp")
    log.info("MCP server started by a client (stdio)")
    mcp.run()
