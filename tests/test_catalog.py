import pytest
from conftest import install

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
