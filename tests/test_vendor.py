"""The page's vendored libraries must be exactly the files recorded in vendor/README.md."""

import hashlib

import pytest

from server.web.app import STATIC_DIR

VENDOR = STATIC_DIR / "vendor"
FILES = {
    "preact.js": (12064, "948b322c19f2fe6f0e9a8ba7f893fe5336666f2c731809f108dcefe4f8b84911"),
    "hooks.js": (3540, "b1db41409d81e5217de2ad204c9cbedb9f2c9d25e98938b08cfa43c75966a354"),
    "htm.js": (1207, "ab33dd3f38059b9be4d5f5350128eefb2356639c4e0bbe9d9e8b3ba75847e9e4"),
}


@pytest.mark.parametrize(("name", "expected"), FILES.items())
def test_vendored_file_is_unchanged(name, expected):
    data = (VENDOR / name).read_bytes()
    assert (len(data), hashlib.sha256(data).hexdigest()) == expected
    assert f"`{expected[1]}`" in (VENDOR / "README.md").read_text("utf-8")


def test_licences_are_kept():
    assert "MIT License" in (VENDOR / "LICENSE-preact").read_text("utf-8")
    assert "Apache License" in (VENDOR / "LICENSE-htm").read_text("utf-8")


def test_vendored_files_are_served_as_javascript(client):
    for name in FILES:
        reply = client.get(f"/static/vendor/{name}")
        assert reply.headers["content-type"].startswith("text/javascript"), name
