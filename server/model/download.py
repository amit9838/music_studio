"""Download and delete model files. Used by download_model.py and the web UI."""

import argparse
import fcntl
import hashlib
import shutil
import threading
import time

import httpx

from ..config import MODELS_DIR
from ..logs import log
from . import catalog

_lock = threading.Lock()
_cancel = threading.Event()
_state: dict[str, str | None] = {"downloading": None, "error": None}  # downloading holds a model id


class Cancelled(Exception):
    """The user cancelled the download."""


def state() -> dict:
    return dict(_state)


def download(model_id: str) -> None:
    """Fetch missing files, continuing any partial ones. Raises if something goes wrong."""
    catalog.folder(model_id).mkdir(parents=True, exist_ok=True)
    files = catalog.files(model_id)
    with open(MODELS_DIR / ".download.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another download is already running") from None
        needed = catalog.total_bytes(model_id) - catalog.downloaded_bytes(model_id)
        if shutil.disk_usage(MODELS_DIR).free < needed + 200_000_000:
            raise RuntimeError(f"Not enough disk space: {needed / 1e6:.0f} MB is needed")
        with httpx.Client(follow_redirects=True, timeout=30) as client:
            for path, (size, sha256) in files.items():
                if not catalog.has(model_id, path):
                    _fetch(client, model_id, path, size, sha256)


def _fetch(client: httpx.Client, model_id: str, path: str, size: int, expected: str) -> None:
    target, part = catalog.local(model_id, path), catalog.partial(model_id, path)
    url = catalog.MODELS[model_id]["url"] + path
    have = catalog.size(part)
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        headers = {"Accept-Encoding": "identity"}
        if have:
            headers["Range"] = f"bytes={have}-"
        with client.stream("GET", url, headers=headers) as response:
            response.raise_for_status()
            # 206 continues the partial file; a plain 200 sends it from the start.
            with open(part, "ab" if response.status_code == 206 else "wb") as f:
                for chunk in response.iter_bytes(1 << 18):
                    if _cancel.is_set():
                        raise Cancelled
                    f.write(chunk)
    with open(part, "rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != expected:
        part.unlink()
        raise RuntimeError(f"{target.name} was damaged in transit. Try again.")
    part.replace(target)
    log.info("Downloaded %s", target.name)


def start(model_id: str) -> None:
    """Download in the background. Does nothing if this model is already here or on its way."""
    catalog.check(model_id)
    with _lock:
        if _state["downloading"] == model_id or catalog.installed(model_id):
            return
        if _state["downloading"]:
            raise ValueError("Another model is downloading. Wait for it to finish or cancel it.")
        _cancel.clear()
        _state.update(downloading=model_id, error=None)
    threading.Thread(target=_run, args=(model_id,), daemon=True).start()


def cancel() -> None:
    """Stop the current download. The partial file is kept so it can continue later."""
    _cancel.set()


def _run(model_id: str) -> None:
    log.info("Download started: %s", model_id)
    error = None
    try:
        download(model_id)
        log.info("Download finished: %s", model_id)
    except Cancelled:
        log.info("Download cancelled: %s", model_id)
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        log.error("Download failed: %s: %s", model_id, error)
    _state.update(downloading=None, error=error)


def delete(model_id: str) -> None:
    catalog.check(model_id)
    with _lock:
        if _state["downloading"]:
            raise ValueError("Wait for the download to finish or cancel it first")
        for file in catalog.removable(model_id):
            file.unlink(missing_ok=True)
        catalog.forget(model_id)
    log.info("Model deleted: %s", model_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download a music model.")
    parser.add_argument(
        "model",
        nargs="?",
        choices=list(catalog.MODELS),
        default=catalog.active(),
        help="default: %(default)s",
    )
    model_id = parser.parse_args().model
    model = catalog.MODELS[model_id]
    name = model["name"]
    if catalog.installed(model_id):
        print(f"{name} is already downloaded.")
        return
    total = catalog.total_bytes(model_id)
    print(f"Licence: {model['license']['name']}. {model['license']['note']}")
    print(f"Downloading {name}")
    start(model_id)
    while _state["downloading"]:
        print(
            f"\r{catalog.downloaded_bytes(model_id) / 1e6:.0f} of {total / 1e6:.0f} MB",
            end="",
            flush=True,
        )
        time.sleep(0.5)
    print()
    if _state["error"]:
        raise SystemExit(f"Download failed: {_state['error']}")
    print("Done.")
    if catalog.missing_libraries(model_id):
        print(f"To use it, also run: {model['install']}")
