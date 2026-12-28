"""Plays written notes with FluidSynth: a small notation, a MIDI file and a WAV file."""

import hashlib
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field

from . import library
from .config import AUDIO_DIR, MODELS_DIR, PYTHON, ROOT
from .logs import log

MODEL = "fluidsynth"  # stands in for a model id in the library
SOUNDFONT = MODELS_DIR / "soundfont" / "MuseScore_General.sf3"
SOUNDFONT_URL = (
    "https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf3"
)
SOUNDFONT_SIZE = 39_900_972
SOUNDFONT_SHA256 = "5b85b6c2c61d10b2b91cddd41efcce7b25cd31c8271d511c73afafbef20b6fa3"

INSTALL = {
    "darwin": "brew install fluid-synth",
    "win32": "choco install fluidsynth (needs Chocolatey)",
}.get(sys.platform, "sudo apt install fluidsynth (or your system's own package manager)")

TICKS = 480  # per beat
DRUM_CHANNEL = 9
MAX_SECONDS = 600
MAX_NOTES = 20_000
MAX_TITLE = 200

# name: (bank, program) in the soundfont
INSTRUMENTS = {
    "piano": (0, 0),
    "electric piano": (0, 4),
    "harpsichord": (0, 6),
    "glockenspiel": (0, 9),
    "music box": (0, 10),
    "vibraphone": (0, 11),
    "marimba": (0, 12),
    "xylophone": (0, 13),
    "tubular bells": (0, 14),
    "organ": (0, 19),
    "accordion": (0, 21),
    "nylon guitar": (0, 24),
    "steel guitar": (0, 25),
    "electric guitar": (0, 27),
    "distortion guitar": (0, 30),
    "acoustic bass": (0, 32),
    "electric bass": (0, 33),
    "synth bass": (0, 38),
    "solo violin": (0, 40),
    "solo viola": (0, 41),
    "solo cello": (0, 42),
    "tremolo strings": (0, 44),
    "pizzicato strings": (0, 45),
    "harp": (0, 46),
    "timpani": (0, 47),
    "strings": (0, 48),
    "slow strings": (0, 49),
    "violins": (20, 48),
    "slow violins": (20, 49),
    "second violins": (25, 48),
    "violas": (30, 48),
    "cellos": (40, 48),
    "basses": (50, 48),
    "choir": (0, 52),
    "trumpet": (0, 56),
    "trombone": (0, 57),
    "tuba": (0, 58),
    "muted trumpet": (0, 59),
    "french horns": (0, 60),
    "brass section": (0, 61),
    "saxophone": (0, 65),
    "oboe": (0, 68),
    "english horn": (0, 69),
    "bassoon": (0, 70),
    "clarinet": (0, 71),
    "piccolo": (0, 72),
    "flute": (0, 73),
    "pan flute": (0, 75),
    "synth lead": (0, 81),
    "synth pad": (0, 89),
    "sitar": (0, 104),
    "steel drums": (0, 114),
    "taiko": (0, 116),
    "concert bass drum": (8, 116),
}
DRUM_KITS = {"drums": 0, "orchestra drums": 48}
DRUMS = {
    "kick": 36,
    "rim": 37,
    "snare": 38,
    "clap": 39,
    "hat": 42,
    "openhat": 46,
    "lowtom": 45,
    "midtom": 47,
    "hightom": 50,
    "crash": 49,
    "ride": 51,
    "tambourine": 54,
    "cowbell": 56,
}
_STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_PITCH = re.compile(r"([A-G])([#b]?)(-?\d)")
_TOKEN = re.compile(r"([^:\s]+):(\d*\.?\d+)([!']*)")

Event = tuple[int, int, bytes]  # tick, order within the tick, MIDI message


class Part(BaseModel):
    """One instrument and the notes it plays, from the start of the piece."""

    model_config = ConfigDict(extra="forbid")

    instrument: str = Field(description="A name from list_instruments")
    notes: str = Field(description="Such as 'C4:1 E4+G4:0.5 r:2 | A4:4!'")
    volume: int = Field(90, ge=0, le=127)
    pan: int = Field(64, ge=0, le=127, description="0 is left, 64 is centre, 127 is right")
    velocity: int = Field(85, ge=1, le=127, description="How hard the notes are played")


def _pitch(name: str, drums: bool) -> int:
    if drums:
        if name not in DRUMS:
            raise ValueError(f"unknown drum {name!r}. Choose from: {', '.join(DRUMS)}")
        return DRUMS[name]
    match = _PITCH.fullmatch(name)
    if not match:
        raise ValueError(f"{name!r} is not a note such as C4, F#3 or Bb5")
    step, accidental, octave = match.groups()
    number = 12 * (int(octave) + 1) + _STEPS[step] + {"#": 1, "b": -1, "": 0}[accidental]
    if not 0 <= number <= 127:
        raise ValueError(f"{name} is out of range")
    return number


def _part_events(part: Part, channel: int, drums: bool) -> tuple[list[Event], int, int]:
    """MIDI events of a part, with its length in ticks and its number of notes."""
    events: list[Event] = []
    position, count = 0.0, 0
    for token in part.notes.replace("|", " ").split():
        match = _TOKEN.fullmatch(token)
        if not match or float(match[2]) <= 0:
            raise ValueError(f"cannot read {token!r}. Write notes like C4:1, E4+G4:0.5 or r:2")
        names, beats, marks = match[1], float(match[2]), match[3]
        start, position = position, position + beats
        if names == "r":
            continue
        velocity = min(127, part.velocity + (18 if "!" in marks else 0))
        on = round(start * TICKS)
        off = max(on + 1, round((start + beats * (0.5 if "'" in marks else 0.95)) * TICKS))
        for pitch in {_pitch(name, drums) for name in names.split("+")}:
            events.append((on, 2, bytes((0x90 | channel, pitch, velocity))))
            events.append((off, 1, bytes((0x80 | channel, pitch, 0))))
            count += 1
    return events, round(position * TICKS), count


def _length(value: int) -> bytes:
    """A MIDI variable-length number."""
    out = [value & 0x7F]
    while value := value >> 7:
        out.append(0x80 | value & 0x7F)
    return bytes(reversed(out))


def _track(events: list[Event], end: int) -> bytes:
    data, last = bytearray(), 0
    for tick, _, message in sorted(events, key=lambda event: event[:2]):
        data += _length(tick - last) + message
        last = tick
    data += _length(max(0, end - last)) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def to_midi(parts: list[Part], tempo: float) -> tuple[bytes, float]:
    """The piece as a MIDI file, and its length in seconds. Raises ValueError if it is wrong."""
    if not 20 <= tempo <= 300:
        raise ValueError("tempo must be between 20 and 300")
    if not parts:
        raise ValueError("Give at least one part")
    # Pitched parts get a channel each. All drum parts share the drum channel.
    channels = [c for c in range(16) if c != DRUM_CHANNEL]
    kits = {p.instrument for p in parts if p.instrument in DRUM_KITS}
    if len(kits) > 1:
        raise ValueError("Use one drum kit per piece")
    if sum(p.instrument not in DRUM_KITS for p in parts) > len(channels):
        raise ValueError(f"Use at most {len(channels)} parts, not counting drums")
    tracks, end, notes = [], 0, 0
    for number, part in enumerate(parts, 1):
        drums = part.instrument in DRUM_KITS
        if drums:
            channel, bank, program = DRUM_CHANNEL, 0, DRUM_KITS[part.instrument]
        elif part.instrument in INSTRUMENTS:
            channel, (bank, program) = channels.pop(0), INSTRUMENTS[part.instrument]
        else:
            raise ValueError(
                f"Part {number}: unknown instrument {part.instrument!r}. See list_instruments."
            )
        try:
            events, ticks, count = _part_events(part, channel, drums)
        except ValueError as exc:
            raise ValueError(f"Part {number} ({part.instrument}): {exc}") from None
        control, name = 0xB0 | channel, part.instrument.encode()
        events += [
            (0, -1, b"\xff\x03" + _length(len(name)) + name),
            (0, 0, bytes((control, 0, bank))),
            (0, 0, bytes((0xC0 | channel, program))),
            (0, 0, bytes((control, 7, part.volume))),
            (0, 0, bytes((control, 10, part.pan))),
        ]
        tracks.append(events)
        end, notes = max(end, ticks), notes + count
    seconds = end / TICKS * 60 / tempo
    if not notes:
        raise ValueError("There are no notes to play")
    if notes > MAX_NOTES:
        raise ValueError(f"Use at most {MAX_NOTES} notes")
    if seconds > MAX_SECONDS:
        raise ValueError(f"The piece is {seconds:.0f} seconds long. The limit is {MAX_SECONDS}.")
    speed = (0, 0, b"\xff\x51\x03" + round(60_000_000 / tempo).to_bytes(3, "big"))
    chunks = [_track([speed], end), *(_track(events, end) for events in tracks)]
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), TICKS) + b"".join(chunks), seconds


def problem() -> str | None:
    """Why FluidSynth cannot be used yet, or None if it is ready."""
    if not shutil.which("fluidsynth"):
        return f"FluidSynth is not installed. Run: {INSTALL}"
    if not SOUNDFONT.is_file() or SOUNDFONT.stat().st_size != SOUNDFONT_SIZE:
        return (
            "The instrument sounds are not downloaded. Run "
            f'"{PYTHON} main.py download soundfont" in {ROOT}'
        )
    return None


def describe() -> dict[str, Any]:
    """What it can play and whether it is ready, for MCP clients and the dashboard."""
    reason = problem()
    return {
        "ready": reason is None,
        "problem": reason,
        "instruments": list(INSTRUMENTS),
        "drum_kits": list(DRUM_KITS),
        "drum_names": list(DRUMS),
    }


def _render(midi: Path, wav: Path) -> float:
    """Play the MIDI file into a WAV file, as loud as it can be. Returns its length."""
    raw = wav.with_suffix(".part")
    command = ["fluidsynth", "-ni", "-q", "-g", "0.3", "-r", "44100", "-T", "wav", "-O", "float"]
    # Unpacking only the instruments in use is much faster than the whole soundfont.
    command += ["-o", "synth.dynamic-sample-loading=1", "-o", "synth.polyphony=1024"]
    command += ["-F", str(raw), str(SOUNDFONT), str(midi)]
    try:
        done = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300
        )
        if done.returncode or not raw.is_file():
            raise RuntimeError(f"FluidSynth failed: {done.stderr.strip()[-300:]}")
        audio, rate = sf.read(raw, dtype="float32")
        peak = float(np.abs(audio).max()) if len(audio) else 0.0
        if not peak:
            raise RuntimeError("FluidSynth made no sound")
        # The last notes can take many seconds to die away, long after they are inaudible.
        heard = np.flatnonzero(np.abs(audio).reshape(len(audio), -1).max(axis=1) > peak / 1000)
        audio = audio[: heard[-1] + rate // 2]
        sf.write(wav, audio * (0.9 / peak), rate)
        return len(audio) / rate
    finally:
        raw.unlink(missing_ok=True)


_turn = threading.Lock()  # one piece at a time in each process


def compose(title: str, parts: list[Part], tempo: float) -> dict[str, Any]:
    """Play a written piece and save it in the library as a WAV and a MIDI file."""
    title = title.strip()
    if not 1 <= len(title) <= MAX_TITLE:
        raise ValueError(f"title must be 1 to {MAX_TITLE} characters")
    data, _ = to_midi(parts, tempo)
    if reason := problem():
        raise ValueError(reason)
    track_id = uuid.uuid4().hex[:8]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower())[:40].strip("-") or "music"
    wav = AUDIO_DIR / f"{slug}-{track_id}.wav"
    midi = wav.with_suffix(".mid")
    started = time.monotonic()
    log.info("%s composing: %d parts, %g BPM, %r", track_id, len(parts), tempo, title)
    try:
        with _turn:
            midi.write_bytes(data)
            seconds = _render(midi, wav)
        library.add_track(
            {
                "id": track_id,
                "prompt": title,
                "seconds": round(seconds, 1),
                "seed": None,
                "guidance": None,
                "temperature": None,
                "file": wav.name,
                "created": time.time(),
                "took_seconds": round(time.monotonic() - started, 1),
                "model": MODEL,
            }
        )
    except BaseException:
        wav.unlink(missing_ok=True)
        midi.unlink(missing_ok=True)
        raise
    log.info("%s done: %s", track_id, wav.name)
    return library.get_track(track_id) | {"status": "done"}


def download() -> None:
    """Fetch the instrument sounds from the terminal, continuing a partial download."""
    if SOUNDFONT.is_file() and SOUNDFONT.stat().st_size == SOUNDFONT_SIZE:
        print("The instrument sounds are already downloaded.")
        return
    print("MuseScore General soundfont. Licence: MIT.")
    SOUNDFONT.parent.mkdir(parents=True, exist_ok=True)
    part = SOUNDFONT.with_name(SOUNDFONT.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have < SOUNDFONT_SIZE:
        headers = {"Accept-Encoding": "identity"} | ({"Range": f"bytes={have}-"} if have else {})
        try:
            with httpx.stream(
                "GET", SOUNDFONT_URL, headers=headers, follow_redirects=True, timeout=30
            ) as response:
                response.raise_for_status()
                resumed = response.status_code == 206
                have = have if resumed else 0
                with open(part, "ab" if resumed else "wb") as file:
                    for chunk in response.iter_bytes(1 << 18):
                        have += file.write(chunk)
                        print(
                            f"\r{have / 1e6:.0f} of {SOUNDFONT_SIZE / 1e6:.0f} MB",
                            end="",
                            flush=True,
                        )
        except httpx.HTTPError as exc:
            raise SystemExit(f"\nDownload failed: {exc}. Run it again to continue.") from None
        print()
    with open(part, "rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != SOUNDFONT_SHA256:
        part.unlink()
        raise SystemExit("The file was damaged in transit. Try again.")
    part.replace(SOUNDFONT)
    print("Done.")
    if not shutil.which("fluidsynth"):
        print(f"To use it, also run: {INSTALL}")
