"""MCP tools: generate short instrumental clips and play written music locally.

The web app serves them at /mcp. Clients that talk over stdio reach them through
"main.py mcp", which forwards to that address (see bridge.py).
"""

import asyncio
import time
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations

from . import clients, library, synth
from .jobs import queue
from .logs import log, source
from .model import catalog
from .prompts import prompt_guide as guide_text

WAIT_SECONDS = 45  # reply before typical MCP client timeouts
PROGRESS_SECONDS = 1  # how often a waiting tool tells the client how far a clip is
# Hints for clients: nothing here reaches beyond this computer, and only two tools add tracks.
READS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
MAKES = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
Result = dict[str, Any]


class LoggedMCP(FastMCP):
    """Writes every tool call and its outcome to the shared log, and notes who is connected."""

    def _client(self) -> tuple[str, str | None]:
        """The client's name and the id of its connection."""
        try:
            context = self.get_context().request_context
        except ValueError:  # called without a client, as the tests do
            return clients.FALLBACK, None
        name = clients.name_of(context.session)
        request = context.request  # the HTTP request, or None over stdio
        session_id = request.headers.get("mcp-session-id") if request is not None else None
        return name, clients.seen(name, session_id)

    async def list_tools(self) -> list[Any]:
        self._client()  # clients ask for the tools as soon as they connect
        return await super().list_tools()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        token = source.set("mcp")
        client, connection = self._client()
        client_token = clients.current.set(client)
        connection_token = clients.connection.set(connection)
        started = time.monotonic()
        details = ", ".join(f"{key}={value!r}" for key, value in arguments.items())
        log.info("Tool call: %s(%s)", name, details)
        try:
            result = await super().call_tool(name, arguments)
            log.info("Tool replied: %s in %.1fs", name, time.monotonic() - started)
            return result
        except asyncio.CancelledError:
            log.warning("Tool call dropped by the client: %s", name)
            raise
        except Exception as exc:
            log.error("Tool failed: %s: %s", name, " ".join(str(exc).split()))
            raise
        finally:
            clients.current.reset(client_token)
            clients.connection.reset(connection_token)
            source.reset(token)


mcp = LoggedMCP("musicgen")


async def _wait(job_id: str, ctx: Context | None) -> Result:
    """Wait for a clip for a while, and report its progress if the client asked for that."""
    job = queue.jobs[job_id]
    deadline = time.monotonic() + WAIT_SECONDS
    reported = -1  # the protocol wants each report to be higher than the last
    while job.unfinished and (left := deadline - time.monotonic()) > 0:
        await asyncio.to_thread(queue.wait, job_id, min(PROGRESS_SECONDS, left))
        if ctx and job.unfinished and job.progress > reported:
            reported = job.progress
            message = "Waiting" if job.status == "queued" else "Generating"
            await ctx.report_progress(reported, 100, message)
    if not job.unfinished:
        return job.public()
    log.info("%s still %s, %s%%", job_id, job.status, job.progress)
    return job.public() | {"next": "Not finished yet. Call check_music with this id."}


@mcp.tool(annotations=MAKES)
async def generate_music(
    prompt: str,
    seconds: float | None = None,
    seed: int | None = None,
    model: str | None = None,
    ctx: Context | None = None,
) -> Result:
    """Generate an instrumental music clip from an English text description.

    Cannot produce vocals or lyrics. Prompts work best when they name the genre,
    instruments, mood and tempo. seconds is 1 to 30 (default 10). Reuse a seed to
    repeat a result. model is an id from list_models that is ready, for this clip only;
    leave it out to use the model the user chose. Returns the WAV file path, or an id for
    check_music if still running.
    """
    return await _wait(queue.submit(prompt, seconds, seed, model=model).id, ctx)


@mcp.tool(annotations=READS)
async def check_music(id: str, ctx: Context | None = None) -> Result:
    """Wait up to 45 seconds for a generate_music job, then return its state or file path.

    Also finds any saved track by its id.
    """
    if id in queue.jobs:
        return await _wait(id, ctx)
    track = library.get_track(id)
    if track:
        return track | {"status": "done"}
    raise ValueError(f"Unknown id {id!r}. Use list_music to see saved tracks.")


@mcp.tool(annotations=READS)
def prompt_guide(model: str | None = None) -> str:
    """Explain what input a model takes and how to write good prompts for it.

    model is an id from list_models; leave it out for the model in use.
    """
    return guide_text(model)


@mcp.tool(annotations=READS)
def list_models() -> list[Result]:
    """List the music models with their skills and licences, and show which one is in use.

    Check license.commercial before making music for commercial use. Pass the id of a
    ready model to generate_music to use it for one clip. The user downloads models and
    changes the one in use on the Models page of the web UI.
    """
    active = catalog.active()
    return [
        catalog.describe(m) | {"ready": not catalog.problem(m), "in_use": m == active}
        for m in catalog.MODELS
    ]


@mcp.tool(annotations=MAKES)
async def compose_music(title: str, parts: list[synth.Part], tempo: float = 120) -> Result:
    """Play music that you write note by note, with FluidSynth and sampled instruments.

    Use this for exact melodies, chords and rhythms, or pieces longer than 30 seconds.
    Use generate_music when a description of the sound is enough. Call list_instruments
    first for the instrument and drum names.

    Each part has one instrument and its notes from the start of the piece, separated by
    spaces. A note is pitch:beats, such as C4:1 (C4 is middle C), F#3:0.5 or Bb5:2. Join
    a chord with +, as in C4+E4+G4:4. r:2 is a rest of two beats. Add ! for an accent or '
    for a short note. Bar lines (|) are optional and ignored. Drum parts use drum names
    for pitches: kick:1 snare+hat:0.5.
    All parts start together, so begin a later entry with a rest, and check that the parts
    add up to the same number of beats. tempo is in beats per minute (20 to 300). A piece
    can have 15 parts plus drums and last 10 minutes. Returns the WAV and MIDI file paths.
    """
    return await asyncio.to_thread(synth.compose, title, parts, tempo)


@mcp.tool(annotations=READS)
def list_instruments() -> Result:
    """List the instruments and drum names for compose_music, and whether it is ready."""
    return synth.describe()


@mcp.tool(annotations=READS)
async def list_music() -> list[Result]:
    """List saved tracks, newest first, including ones made in the web UI."""
    return await asyncio.to_thread(library.list_tracks)
