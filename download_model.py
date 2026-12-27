"""Download the MusicGen model files. Run directly, or press Download in the web UI."""
import fcntl
import hashlib
import shutil
import threading

import httpx

import studio

# Pinned version, so every install gets the same files.
BASE_URL = ("https://huggingface.co/Xenova/musicgen-small/resolve/"
            "6a8096dabfff72909ef5eae41461408e29ae20fd/")
FILES = {  # path: (bytes, sha256)
    "tokenizer.json":
        (2422191, "a45ba2af379e1d559dbbdf176bb6a338945019534a20e15e07d22bbd0a7544b3"),
    "onnx/encodec_decode_quantized.onnx":
        (59878565, "1b2a729fd329ad5390f209234c697f56c8d8f03ee6c273959b7adbccd2d4ac66"),
    "onnx/text_encoder_quantized.onnx":
        (110443015, "336afda84d24205409f20e71da691e5c21585e32aa86e3e38d73543ac6d481fc"),
    "onnx/decoder_model_merged_quantized.onnx":
        (428422300, "9dade5431ef5f3690cde7449d8e881b2d596d1ee5c6472752787d7d470d67091"),
}
TOTAL = sum(size for size, _ in FILES.values())

_lock = threading.Lock()
_state = {"downloading": False, "error": None}


def _target(path):
    return studio.MODEL_DIR / path.rsplit("/", 1)[-1]


def _part(path):
    target = _target(path)
    return target.with_name(target.name + ".part")


def _size(file):
    try:
        return file.stat().st_size
    except FileNotFoundError:
        return 0


def _has(path):
    return _size(_target(path)) == FILES[path][0]


def installed():
    return all(_has(path) for path in FILES)


def status():
    done = sum(FILES[p][0] if _has(p) else min(_size(_part(p)), FILES[p][0]) for p in FILES)
    return {"installed": installed(), "total": TOTAL, "done": done, **_state}


def download():
    """Fetch missing files, continuing any partial ones. Raises if something goes wrong."""
    studio.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with open(studio.MODEL_DIR / ".download.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another download is already running") from None
        needed = TOTAL - status()["done"]
        if shutil.disk_usage(studio.MODEL_DIR).free < needed + 200_000_000:
            raise RuntimeError(f"Not enough disk space: {needed / 1e6:.0f} MB is needed")
        with httpx.Client(follow_redirects=True, timeout=30) as client:
            for path in FILES:
                if not _has(path):
                    _fetch(client, path)


def _fetch(client, path):
    size, expected = FILES[path]
    part = _part(path)
    have = _size(part)
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        headers = {"Accept-Encoding": "identity"}
        if have:
            headers["Range"] = f"bytes={have}-"
        with client.stream("GET", BASE_URL + path, headers=headers) as response:
            response.raise_for_status()
            # 206 continues the partial file; a plain 200 sends it from the start.
            with open(part, "ab" if response.status_code == 206 else "wb") as f:
                for chunk in response.iter_bytes(1 << 18):
                    f.write(chunk)
    with open(part, "rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != expected:
        part.unlink()
        raise RuntimeError(f"{_target(path).name} was damaged in transit. Try again.")
    part.replace(_target(path))
    studio.log.info("Downloaded %s", _target(path).name)


def start():
    """Download in the background. Does nothing if one is running or not needed."""
    with _lock:
        if _state["downloading"] or installed():
            return
        _state.update(downloading=True, error=None)
    threading.Thread(target=_run, daemon=True).start()


def _run():
    studio.log.info("Model download started")
    error = None
    try:
        download()
        studio.log.info("Model download finished")
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        studio.log.error("Model download failed: %s", error)
    _state.update(downloading=False, error=error)


if __name__ == "__main__":
    if installed():
        print("The model is already downloaded.")
    else:
        start()
        while _state["downloading"]:
            print(f"\r{status()['done'] / 1e6:.0f} of {TOTAL / 1e6:.0f} MB", end="", flush=True)
            threading.Event().wait(0.5)
        print()
        raise SystemExit(f"Download failed: {_state['error']}" if _state["error"] else print("Done."))
