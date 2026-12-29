import asyncio
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from conftest import call
from mcp.server.fastmcp.exceptions import ToolError

from server import library, mcp_server, synth
from server.config import AUDIO_DIR
from server.synth import Part, to_midi


@pytest.fixture
def player(monkeypatch):
    """Stands in for FluidSynth and the soundfont."""

    def run(command, **_):
        raw = command[command.index("-F") + 1]
        tone = np.full((44100, 2), 0.1, dtype="float32")
        sf.write(raw, tone, 44100, format="WAV", subtype="FLOAT")
        return type("Done", (), {"returncode": 0, "stderr": ""})

    monkeypatch.setattr(synth, "problem", lambda: None)
    monkeypatch.setattr(synth.subprocess, "run", run)


def test_midi_file():
    data, seconds = to_midi([Part(instrument="piano", notes="C4:1 r:1 | E4+G4:2!")], tempo=120)
    assert seconds == 2
    assert data[:14] == b"MThd\x00\x00\x00\x06\x00\x01\x00\x02\x01\xe0"
    assert data.count(b"MTrk") == 2
    assert b"\xff\x51\x03\x07\xa1\x20" in data  # 500,000 microseconds per beat
    assert b"\x90\x3c\x55" in data  # middle C at the normal velocity
    assert b"\x90\x40\x67" in data  # E4, accented


def test_drums_use_their_own_channel():
    parts = [Part(instrument="drums", notes="kick:1"), Part(instrument="flute", notes="A5:1")]
    data, _ = to_midi(parts, 100)
    assert b"\x99\x24" in data
    assert b"\x90\x51" in data


@pytest.mark.parametrize(
    ("instrument", "notes", "reason"),
    [
        ("kazoo", "C4:1", "unknown instrument"),
        ("piano", "H4:1", "not a note"),
        ("piano", "C4", "cannot read"),
        ("piano", "C4:0", "cannot read"),
        ("piano", "B9:1", "out of range"),
        ("drums", "C4:1", "unknown drum"),
        ("piano", "r:4", "no notes"),
        ("piano", "C4:9999", "limit is 600"),
    ],
)
def test_mistakes_are_explained(instrument, notes, reason):
    with pytest.raises(ValueError, match=reason):
        to_midi([Part(instrument=instrument, notes=notes)], 120)


def test_too_many_parts():
    part = Part(instrument="piano", notes="C4:1")
    to_midi([part] * 15, 120)
    with pytest.raises(ValueError, match="at most 15"):
        to_midi([part] * 16, 120)


def test_compose_saves_and_deletes_a_track(player, client):
    arguments = {"title": "Little Tune", "parts": [{"instrument": "piano", "notes": "C4:1"}]}
    content = asyncio.run(mcp_server.mcp.call_tool("compose_music", arguments))
    blocks = content[0] if isinstance(content, tuple) else content
    track = json.loads(blocks[0].text)
    assert (track["status"], track["model"], track["seconds"]) == ("done", "fluidsynth", 1)
    assert Path(track["midi_path"]).read_bytes()[:4] == b"MThd"
    listed = call(client, "studio_status")["tracks"][0]
    files = [Path(track["path"]), Path(track["midi_path"])]
    assert (listed["id"], listed["bytes"]) == (track["id"], sum(f.stat().st_size for f in files))
    assert client.get(f"/tracks/{track['id']}/audio").status_code == 200
    assert call(client, "studio_status")["synth"]["pieces"] == 1
    notes = client.get(f"/tracks/{track['id']}/midi")
    assert (notes.status_code, notes.content[:4]) == (200, b"MThd")
    library.delete_track(track["id"])
    assert client.get(f"/tracks/{track['id']}/midi").status_code == 404
    assert not list(AUDIO_DIR.glob("little-tune*"))


def test_silence_at_the_end_is_trimmed(player, monkeypatch):
    def run(command, **_):
        sound = np.zeros((44100 * 10, 2), dtype="float32")
        sound[:44100] = 0.1
        sf.write(command[command.index("-F") + 1], sound, 44100, format="WAV", subtype="FLOAT")
        return type("Done", (), {"returncode": 0, "stderr": ""})

    monkeypatch.setattr(synth.subprocess, "run", run)
    track = synth.compose("Short", [Part(instrument="piano", notes="C4:1")], 120)
    assert track["seconds"] == 1.5


def test_failed_render_leaves_nothing(player, monkeypatch):
    def fail(*_, **__):
        return type("Done", (), {"returncode": 1, "stderr": "bad file"})

    monkeypatch.setattr(synth.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="bad file"):
        synth.compose("Broken", [Part(instrument="piano", notes="C4:1")], 120)
    assert not list(AUDIO_DIR.glob("broken*"))
    assert not library.list_tracks()


def test_missing_soundfont_is_explained(monkeypatch, client):
    monkeypatch.setattr(synth.shutil, "which", lambda _: "/bin/fluidsynth")
    assert "download soundfont" in mcp_server.list_instruments()["problem"]
    status = call(client, "studio_status")["synth"]
    assert (status["ready"], status["pieces"]) == (False, 0)
    assert "download soundfont" in status["problem"]
    arguments = {"title": "x", "parts": [{"instrument": "piano", "notes": "C4:1"}]}
    with pytest.raises(ToolError, match="download soundfont"):
        asyncio.run(mcp_server.mcp.call_tool("compose_music", arguments))
