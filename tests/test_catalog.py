import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from conftest import call, install

from server.model import catalog, download


def names(files):
    return {file.name for file in files}


def test_nothing_installed():
    assert catalog.active() == "small-8bit"
    assert "not downloaded" in catalog.problem("small-8bit")
    assert catalog.removable("small-8bit") == []


def test_models_share_files(ready):
    assert catalog.problem("small-8bit") is None
    # The 4-bit model only lacks its own decoder, and must not offer to delete shared files.
    missing = catalog.total_bytes("small-4bit") - catalog.downloaded_bytes("small-4bit")
    assert missing == catalog.files("small-4bit")["onnx/decoder_model_merged_q4.onnx"][0]
    assert catalog.removable("small-4bit") == []


def test_delete_keeps_files_another_model_needs(ready):
    install("small-4bit")
    catalog.set_active("small-4bit")
    download.delete("small-4bit")
    assert catalog.installed("small-8bit")
    assert catalog.active() == "small-8bit"
    download.delete("small-8bit")
    assert list(catalog.folder("small-8bit").iterdir()) == []


def test_missing_libraries_block_a_model(ready, monkeypatch):
    install("magenta-small")
    monkeypatch.setitem(catalog.MODELS["magenta-small"], "libraries", {"no_such_module": "x"})
    with pytest.raises(ValueError, match="uv sync --extra magenta"):
        catalog.set_active("magenta-small")
    monkeypatch.setitem(catalog.MODELS["magenta-small"], "libraries", {})
    catalog.set_active("magenta-small")
    assert catalog.active() == "magenta-small"


def test_every_model_states_skills_and_licence():
    for model_id in catalog.MODELS:
        details = catalog.describe(model_id)
        assert details["skills"]
        assert details["license"]["url"].startswith("https://")
        assert isinstance(details["license"]["commercial"], bool)


@pytest.mark.parametrize("model_id", catalog.MODELS)
def test_every_model_has_what_the_list_shows(model_id):
    model = catalog.describe(model_id)
    assert 0 < len(model["best_for"]) <= 30, "it must fit on one line"
    assert set(model["requires"]) == {"computer", "memory", "speed"}
    assert not model["license"].get("conditions") or model["license"]["commercial"]


@pytest.mark.parametrize(
    ("system", "chip", "version", "magenta", "musicgen"),
    [
        ("darwin", "arm64", "14.2", None, None),
        ("darwin", "arm64", "13.6", "Needs macOS 14 or later", "Needs macOS 14 or later"),
        ("linux", "x86_64", "", "Needs a Mac with Apple Silicon", None),
        ("linux", "aarch64", "", "Needs a Mac with Apple Silicon", None),
    ],
)
def test_checks_the_computer(monkeypatch, system, chip, version, magenta, musicgen):
    monkeypatch.setattr(catalog.sys, "platform", system)
    monkeypatch.setattr(catalog.platform, "machine", lambda: chip)
    monkeypatch.setattr(catalog.platform, "mac_ver", lambda: (version, ("", "", ""), chip))
    assert catalog.unsuitable("magenta-small") == magenta
    assert catalog.unsuitable("small-8bit") == musicgen


def test_unsuitable_model_is_not_downloaded(monkeypatch):
    monkeypatch.setattr(catalog, "unsuitable", lambda model_id: "Needs a better computer")
    with pytest.raises(ValueError, match="better computer"):
        download.start("magenta-small")
    assert download.state()["downloading"] is None


def test_checks_the_disk_space(monkeypatch, client):
    monkeypatch.setattr(catalog.shutil, "disk_usage", lambda place: SimpleNamespace(free=10**8))
    assert catalog.lacks_space("small-8bit") == "Needs 0.8 GB of free disk space"
    models = {m["id"]: m for m in call(client, "studio_status")["models"]["models"]}
    assert models["small-8bit"]["blocked"] == "Needs 0.8 GB of free disk space"
    install("small-8bit")
    assert catalog.lacks_space("small-8bit") is None


def test_import_caches_are_cleared_by_one_request_at_a_time(monkeypatch):
    inside, most = 0, 0

    def clear():
        nonlocal inside, most
        inside += 1
        most = max(most, inside)
        time.sleep(0.01)
        inside -= 1

    monkeypatch.setattr(catalog.importlib, "invalidate_caches", clear)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(catalog.missing_libraries, ["small-8bit"] * 16))
    assert most == 1
