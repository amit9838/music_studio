import hashlib

import httpx
import pytest

from server.model import catalog, download

CONTENT = b"model data " * 1000


@pytest.fixture
def remote(monkeypatch):
    """Serves one small file in place of a real model, and records requested ranges."""
    monkeypatch.setitem(
        catalog.MODELS["small-8bit"],
        "files",
        {"a/file.bin": (len(CONTENT), hashlib.sha256(CONTENT).hexdigest())},
    )
    ranges = []

    def respond(request):
        start = request.headers.get("range")
        ranges.append(start)
        if start:
            return httpx.Response(206, content=CONTENT[int(start[6:-1]) :])
        return httpx.Response(200, content=CONTENT)

    real_client = httpx.Client
    monkeypatch.setattr(
        download.httpx,
        "Client",
        lambda **options: real_client(transport=httpx.MockTransport(respond), **options),
    )
    return ranges


def test_download(remote):
    download.download("small-8bit")
    assert catalog.local("small-8bit", "a/file.bin").read_bytes() == CONTENT
    assert remote == [None]


def test_continues_partial_file(remote):
    catalog.folder("small-8bit").mkdir(parents=True, exist_ok=True)
    catalog.partial("small-8bit", "a/file.bin").write_bytes(CONTENT[:4000])
    download.download("small-8bit")
    assert catalog.local("small-8bit", "a/file.bin").read_bytes() == CONTENT
    assert remote == ["bytes=4000-"]


def test_rejects_damaged_file(remote):
    catalog.folder("small-8bit").mkdir(parents=True, exist_ok=True)
    catalog.partial("small-8bit", "a/file.bin").write_bytes(b"x" * 4000)
    with pytest.raises(RuntimeError, match="damaged"):
        download.download("small-8bit")
    assert not catalog.installed("small-8bit")
    assert not catalog.partial("small-8bit", "a/file.bin").exists()
