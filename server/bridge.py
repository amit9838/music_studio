"""Connects an MCP client that talks over stdio to the studio's MCP endpoint.

The studio (the web app) is the one process that holds a model, so every client shares it.
"main.py mcp" starts the studio in the background when it is not running, then passes each
message from the client to /mcp and each reply back. It loads no model and no heavy library.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from .config import PYTHON, ROOT, VERSION, WEB
from .logs import log, setup_logging

APP = "music-studio"  # what /health says, so the bridge never talks to another program
MCP_URL = f"{WEB.url}/mcp"
START_SECONDS = 60
# Longer than the 45 seconds a tool waits for a clip, so replies are not cut off.
TIMEOUT = httpx.Timeout(10, read=120)
INTERNAL_ERROR = -32603
SESSION = "Mcp-Session-Id"
# The studio adds this to its 404 when the user ended the session, rather than time or a restart.
STOPPED_HEADER = "Music-Studio-Stopped"
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}
STOPPED = (
    "The user stopped this connection in Music Studio. Reconnect this MCP server to use it again."
)


class Bridge:
    """Forwards JSON-RPC messages, one line each, to a streamable HTTP MCP endpoint."""

    def __init__(
        self,
        http: httpx.Client,
        url: str,
        write: Callable[[str], None],
        on_stop: Callable[[], None] = lambda: None,
    ) -> None:
        self._http = http
        self._url = url
        self._write = write
        self._on_stop = on_stop  # called when the user ends this connection in the studio
        self._headers = _new_headers()
        self._hello: dict | None = None  # the client's initialize request, to connect again
        self._reconnecting = threading.Lock()

    def handle(self, line: str) -> None:
        """Send one message from the client, and write every reply. Never raises."""
        try:
            message = json.loads(line)
        except ValueError:
            log.warning("Ignored a line that is not JSON")
            return
        try:
            for reply in self._send(message):
                self._write(json.dumps(reply))
        except (httpx.HTTPError, ValueError) as exc:
            stopped = _stopped(exc)
            text = STOPPED if stopped else _explain(exc)
            log.warning("%s", text)
            if "id" in message and "method" in message:  # a request, which needs an answer
                self._write(json.dumps(_error(message["id"], text)))
            if stopped:
                self._on_stop()

    def _send(self, message: dict) -> Iterator[dict]:
        """Post a message. If its session has expired, connect again and post it once more."""
        if isinstance(message, dict) and message.get("method") == "initialize":
            self._hello = message
        try:
            yield from self._post(message, self._headers)
        except httpx.HTTPStatusError as exc:
            lost = exc.request.headers.get(SESSION)
            if exc.response.status_code != 404 or not lost or _stopped(exc) or not self._hello:
                raise
            self._reconnect(self._hello, lost)
            yield from self._post(message, self._headers)

    def _reconnect(self, hello: dict, lost: str) -> None:
        """Open a new session in place of the lost one, unless another request already has."""
        with self._reconnecting:
            if self._headers.get(SESSION) != lost:
                return
            headers = _new_headers()
            for message in (hello, INITIALIZED):
                for reply in self._post(message, headers):
                    if "error" in reply:
                        raise ValueError("it refused to open a new session")
            self._headers = headers  # only now, so other requests never see half a session
            log.info("Connected again: the studio had ended the session")

    def close(self) -> None:
        """End the session, so the studio forgets this client at once."""
        if SESSION in self._headers:
            # If the studio has stopped, the session has ended anyway.
            with contextlib.suppress(httpx.HTTPError):
                self._http.delete(self._url, headers=self._headers)

    def _post(self, message: dict, headers: dict[str, str]) -> Iterator[dict]:
        """Yield each reply, and keep the session and protocol version it sets in headers."""
        with self._http.stream("POST", self._url, json=message, headers=headers) as reply:
            if reply.is_error:
                reply.read()
                raise httpx.HTTPStatusError(_detail(reply), request=reply.request, response=reply)
            if session := reply.headers.get(SESSION):
                headers[SESSION] = session
            if reply.status_code == 202:  # a notification, which has no answer
                return
            if reply.headers.get("content-type", "").startswith("text/event-stream"):
                for line in reply.iter_lines():
                    if line.startswith("data:") and line[5:].strip():
                        yield _remember(json.loads(line[5:]), headers)
            else:
                reply.read()
                yield _remember(reply.json(), headers)


def _new_headers() -> dict[str, str]:
    return {"Accept": "application/json, text/event-stream"}


def _remember(reply: dict, headers: dict[str, str]) -> dict:
    """Send the protocol version that the client and studio agreed on with each request."""
    version = (reply.get("result") or {}).get("protocolVersion")
    if isinstance(version, str):
        headers["MCP-Protocol-Version"] = version
    return reply


def _stopped(exc: Exception) -> bool:
    """Whether the studio refused a message because the user ended this session."""
    return isinstance(exc, httpx.HTTPStatusError) and STOPPED_HEADER in exc.response.headers


def _error(request_id: Any, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": INTERNAL_ERROR, "message": text}}


def _detail(reply: httpx.Response) -> str:
    try:
        data = reply.json()
    except ValueError:
        return f"The studio answered {reply.status_code}"
    if isinstance(data, dict):
        found = data.get("error")
        if isinstance(found, dict):  # a JSON-RPC error from the MCP endpoint
            found = found.get("message")
        if isinstance(found, str):
            return found
    return f"The studio answered {reply.status_code}"


def _explain(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return str(exc)
    if isinstance(exc, httpx.TransportError):
        return (
            f"Music Studio stopped responding at {WEB.url}. Start it again with "
            f'"{PYTHON} main.py web" in {ROOT}, then reconnect this MCP server.'
        )
    return f"The studio sent a reply that could not be read: {exc}"


def studio_version(http: httpx.Client) -> str | None:
    """The version of the studio at the configured address, or None if nothing answers.

    Raises SystemExit if another program uses the address.
    """
    try:
        data = http.get(f"{WEB.url}/health").json()
    except httpx.TransportError:
        return None
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("app") != APP:
        raise SystemExit(
            f"Another program uses {WEB.url}. Choose a free port in config.toml under [web]."
        )
    return str(data.get("version"))


def _start_studio() -> None:
    """Start the web app in the background. It keeps running after this client leaves."""
    command = [sys.executable, str(ROOT / "main.py"), "web"]
    quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(command, cwd=ROOT, creationflags=flags, **quiet)
    else:
        subprocess.Popen(command, cwd=ROOT, start_new_session=True, **quiet)


def ensure_studio(http: httpx.Client, start: Callable[[], None] = _start_studio) -> None:
    """Make sure that this version of the studio is running. Raises SystemExit if it cannot."""
    version = studio_version(http)
    if version is None:
        log.info("Starting the studio at %s", WEB.url)
        start()
        deadline = time.monotonic() + START_SECONDS
        while version is None and time.monotonic() < deadline:
            time.sleep(0.25)
            version = studio_version(http)
        if version is None:
            raise SystemExit(f"Music Studio did not start at {WEB.url}. See data/music.log.")
    if version != VERSION:
        raise SystemExit(
            f"Music Studio {version} is running, but this is {VERSION}. Restart the web app."
        )


def run() -> None:
    setup_logging("bridge")
    with httpx.Client(timeout=TIMEOUT) as http:
        try:
            ensure_studio(http)
        except SystemExit as exc:
            log.error("%s", exc)
            raise
        log.info("Started: an MCP client connected over stdio")
        lock = threading.Lock()

        def write(text: str) -> None:
            with lock:  # replies from several requests must not mix
                sys.stdout.buffer.write(text.encode() + b"\n")
                sys.stdout.buffer.flush()

        def stop() -> None:
            log.info("Stopped: the user ended this connection in the studio")
            # The main thread is blocked reading stdin, so end the process from here. Every
            # reply has been flushed, and the client sees its server exit, as on a crash.
            os._exit(0)

        bridge = Bridge(http, MCP_URL, write, on_stop=stop)
        # MCP messages are UTF-8 on every system, whatever the console uses.
        lines = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
        # A clip can take a while, so other requests must not wait behind it.
        with ThreadPoolExecutor(max_workers=8) as pool:
            for line in lines:
                if line.strip():
                    pool.submit(bridge.handle, line)
        bridge.close()
        log.info("Stopped: the MCP client disconnected")
