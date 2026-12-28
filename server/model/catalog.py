"""The models on offer: files, skills and licences, and which one is in use."""

import importlib
import importlib.util
import platform
import shutil
import sys
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..config import DATA_DIR, MODELS_DIR

Files = dict[str, tuple[int, str]]  # path: (bytes, sha256)

# Versions are pinned, so every install gets the same files.
_APPLE_ONLY = "Mac with Apple Silicon (M1 or later) and macOS 14 or later"
_ANY_COMPUTER = f"{_APPLE_ONLY}, 64-bit Linux, or Windows 10 or later (Intel or AMD)"
# Memory is the peak of the whole app, and speed is one run, for a 30 second clip on an Apple M1
# with 8 GB. Measure again when a model or its code changes.
_MUSICGEN = {
    "engine": "musicgen",
    "folder": "musicgen-small",
    "url": "https://huggingface.co/Xenova/musicgen-small/resolve/"
    "6a8096dabfff72909ef5eae41461408e29ae20fd/",
    "output": "mono 32 kHz WAV",
    "license": {
        "name": "CC BY-NC 4.0",
        "url": "https://creativecommons.org/licenses/by-nc/4.0/",
        "commercial": False,
        "note": "Non-commercial use only.",
    },
    "libraries": {},
}
_MUSICGEN_SHARED = {
    "tokenizer.json": (2422191, "a45ba2af379e1d559dbbdf176bb6a338945019534a20e15e07d22bbd0a7544b3"),
    "onnx/encodec_decode_quantized.onnx": (
        59878565,
        "1b2a729fd329ad5390f209234c697f56c8d8f03ee6c273959b7adbccd2d4ac66",
    ),
    "onnx/text_encoder_quantized.onnx": (
        110443015,
        "336afda84d24205409f20e71da691e5c21585e32aa86e3e38d73543ac6d481fc",
    ),
}
DEFAULT = "small-8bit"
MODELS: dict[str, dict[str, Any]] = {
    "small-8bit": _MUSICGEN
    | {
        "name": "MusicGen Small 8-bit",
        "about": "The standard choice. Runs on the processor.",
        "best_for": "Short, simple melodies",
        "requires": {
            "computer": _ANY_COMPUTER,
            "memory": "8 GB. Uses up to 4.0 GB for a 30 second clip, or 2.2 GB for 10 seconds",
            "speed": "About 80 seconds for a 30 second clip on an M1. Uses the processor",
        },
        "skills": ["Short instrumental clips", "Melodies and mixed genres", "Descriptive prompts"],
        "decoder": "decoder_model_merged_quantized.onnx",
        "files": _MUSICGEN_SHARED
        | {
            "onnx/decoder_model_merged_quantized.onnx": (
                428422300,
                "9dade5431ef5f3690cde7449d8e881b2d596d1ee5c6472752787d7d470d67091",
            ),
        },
    },
    "small-4bit": _MUSICGEN
    | {
        "name": "MusicGen Small 4-bit",
        "about": "Smaller download, stronger compression. Clips may sound different or rougher.",
        "best_for": "Smaller, rougher sound",
        "requires": {
            "computer": _ANY_COMPUTER,
            "memory": "8 GB. Its use has not been measured yet",
            "speed": "Not measured yet. Uses the processor",
        },
        "skills": ["Short instrumental clips", "Melodies and mixed genres", "Descriptive prompts"],
        "decoder": "decoder_model_merged_q4.onnx",
        "files": _MUSICGEN_SHARED
        | {
            "onnx/decoder_model_merged_q4.onnx": (
                302373739,
                "78915f801eb40fb323fa2362ffc97bdf05099eaf21b14f5441e13813ef5eef38",
            ),
        },
    },
    "magenta-small": {
        "name": "Magenta RealTime 2 Small",
        "about": "Google's model for beats and grooves. Needs an Apple Silicon Mac.",
        "best_for": "Beats, loops and grooves",
        "apple_only": True,
        "requires": {
            "computer": _APPLE_ONLY,
            "memory": "8 GB. Uses up to 0.9 GB for a 30 second clip",
            "speed": "About 36 seconds for a 30 second clip on an M1. Uses the graphics chip",
        },
        "skills": [
            "Beats, with drums switched on or off by your prompt",
            "Loops and grooves",
            'Short style prompts such as "disco funk"',
            "Stereo sound",
        ],
        "engine": "magenta",
        "folder": "magenta-realtime-2-small",
        "url": "https://huggingface.co/google/magenta-realtime-2/resolve/"
        "696c73aabc7e667da01503ed99fa93be70a3b97e/",
        "output": "stereo 48 kHz WAV",
        "license": {
            "name": "CC BY 4.0",
            "url": "https://huggingface.co/google/magenta-realtime-2#terms-of-use",
            "commercial": True,
            "note": "Commercial use allowed. Google claims no rights in your clips, "
            "but they must not infringe other people's rights.",
        },
        # module: needed to run this model
        "libraries": {
            "mlx": "mlx",
            "ai_edge_litert": "ai-edge-litert",
            "sentencepiece": "sentencepiece",
        },
        "install": "uv sync --extra magenta",
        "files": {
            "models/mrt2_small/mrt2_small_state.safetensors": (
                8677122,
                "2f159cf033176b2cccc7a8c25057ffcc72734463da3c01fe76748a515fcd46a1",
            ),
            "resources/musiccoca/spm.model": (
                517448,
                "ff325a99b61ba5726cf6437cde6eefbb633dbaa363a684f7a97ed99b55202cca",
            ),
            "resources/musiccoca/pretrained_vector_quantizer.tflite": (
                72422108,
                "7a8a19e2119ad405818eae84a331a970f1a582b3389d4bfd27814f75b455a444",
            ),
            "resources/musiccoca/mapper.tflite": (
                86166664,
                "2f9743cc8f121a588b69c7f4d79a2a4111ce81864cbde8830054cd5e97f3d717",
            ),
            "resources/musiccoca/text_encoder.tflite": (
                418674324,
                "e1222e3418cbe8cc2623939571bae8e9ab6f0d511404b0d83da69f4e6e11b272",
            ),
            "models/mrt2_small/mrt2_small.mlxfn": (
                454996538,
                "72d90625354c621e045e347b18f56889e6881994ec206781213b5ffa71c9bb39",
            ),
        },
    },
    "stable-audio-small": {
        "name": "Stable Audio 3 Small Music",
        "about": "Stability AI's fast music model. Needs an Apple Silicon Mac.",
        "best_for": "Instrumentals in many genres",
        "apple_only": True,
        "requires": {
            "computer": _APPLE_ONLY,
            "memory": "8 GB. Uses up to 3.0 GB for a 30 second clip",
            "speed": "About 9 seconds for a 30 second clip on an M1. Uses the graphics chip",
        },
        "skills": [
            "Instrumental music in many genres",
            "Descriptive prompts with a tempo in BPM",
            "Stereo sound",
        ],
        "engine": "stable_audio",
        "adjustable": False,
        "folder": "stable-audio-3-small-music",
        "url": "https://huggingface.co/stabilityai/stable-audio-3-optimized/resolve/"
        "30cb2644da54bfa63275d1bc7f1fa67fc718680f/",
        "output": "stereo 44.1 kHz WAV",
        "license": {
            "name": "Stability AI Community License",
            "url": "https://stability.ai/community-license-agreement",
            "commercial": True,
            "conditions": True,
            "note": "Commercial use allowed if you register with Stability AI and your yearly "
            "revenue is under US $1 million. Powered by Stability AI.",
        },
        "libraries": {"mlx": "mlx", "sentencepiece": "sentencepiece"},
        "install": "uv sync --extra magenta",
        "files": {
            "MLX/same_s_decoder_f32.npz": (
                218090820,
                "909928a8e6937c1ebe6ac4b729f0462bd3773704a11ea18278e42671dc69bfe4",
            ),
            "MLX/t5gemma_f16.npz": (
                567443068,
                "8deb20489f36d9aec539f26c9c67321f99bc5fe300d470435ed6e76be4f16bbd",
            ),
            "MLX/dit_sm-music_f16.npz": (
                919193814,
                "8ed3f38e2597f361ee675051f1265d9aa2ae2fffce1c61acd2e9fe31e1db1cbc",
            ),
        },
    },
}
_ACTIVE_FILE = DATA_DIR / "active_model"
_imports = threading.Lock()


def check(model_id: str) -> None:
    if model_id not in MODELS:
        raise ValueError(f"Unknown model {model_id!r}. Choose from: {', '.join(MODELS)}")


def files(model_id: str) -> Files:
    return MODELS[model_id]["files"]


def folder(model_id: str) -> Path:
    return MODELS_DIR / MODELS[model_id]["folder"]


def local(model_id: str, path: str) -> Path:
    return folder(model_id) / path.rsplit("/", 1)[-1]


def partial(model_id: str, path: str) -> Path:
    file = local(model_id, path)
    return file.with_name(file.name + ".part")


def size(file: Path) -> int:
    try:
        return file.stat().st_size
    except FileNotFoundError:
        return 0


def has(model_id: str, path: str) -> bool:
    return size(local(model_id, path)) == files(model_id)[path][0]


def installed(model_id: str) -> bool:
    return all(has(model_id, path) for path in files(model_id))


def missing_libraries(model_id: str) -> list[str]:
    # Python's import caches break when two requests clear them at the same time.
    with _imports:
        importlib.invalidate_caches()
        return [
            package
            for module, package in MODELS[model_id]["libraries"].items()
            if importlib.util.find_spec(module) is None
        ]


def unsuitable(model_id: str) -> str | None:
    """Why this computer can never run the model, or None if it can."""
    apple_silicon = sys.platform == "darwin" and platform.machine() == "arm64"
    if MODELS[model_id].get("apple_only") and not apple_silicon:
        return "Needs a Mac with Apple Silicon"
    if sys.platform == "darwin" and int(platform.mac_ver()[0].split(".")[0]) < 14:
        return "Needs macOS 14 or later"
    return None


def lacks_space(model_id: str) -> str | None:
    """How much disk space the rest of the download needs, or None if there is enough."""
    needed = total_bytes(model_id) - downloaded_bytes(model_id)
    if not needed:
        return None
    needed += 200_000_000  # room for the system to keep working
    place = next(p for p in (MODELS_DIR, *MODELS_DIR.parents) if p.exists())
    if shutil.disk_usage(place).free < needed:
        return f"Needs {needed / 1e9:.1f} GB of free disk space"
    return None


def problem(model_id: str) -> str | None:
    """Why this model cannot be used yet, or None if it is ready."""
    if not installed(model_id):
        return f"{MODELS[model_id]['name']} is not downloaded"
    if missing_libraries(model_id):
        return (
            f"{MODELS[model_id]['name']} needs extra libraries. Run: {MODELS[model_id]['install']}"
        )
    return None


def active() -> str:
    """The chosen model, or another ready one if the chosen one cannot be used."""
    try:
        chosen = _ACTIVE_FILE.read_text().strip()
    except FileNotFoundError:
        chosen = DEFAULT
    if chosen not in MODELS:
        chosen = DEFAULT
    return next((m for m in (chosen, *MODELS) if not problem(m)), chosen)


def set_active(model_id: str) -> None:
    check(model_id)
    if reason := problem(model_id):
        raise ValueError(reason)
    _ACTIVE_FILE.write_text(model_id)


def forget(model_id: str) -> None:
    """Go back to the default choice if this model was the chosen one."""
    if _ACTIVE_FILE.exists() and _ACTIVE_FILE.read_text().strip() == model_id:
        _ACTIVE_FILE.unlink()


def downloaded_bytes(model_id: str) -> int:
    return sum(
        expected if has(model_id, path) else min(size(partial(model_id, path)), expected)
        for path, (expected, _) in files(model_id).items()
    )


def total_bytes(model_id: str) -> int:
    return sum(expected for expected, _ in files(model_id).values())


def removable(model_id: str) -> list[Path]:
    """Local files to delete with this model, keeping any that another model needs."""

    def on_disk(m: str, paths: Iterable[str]) -> list[Path]:
        return [f for path in paths for f in (local(m, path), partial(m, path)) if f.exists()]

    siblings = [m for m in MODELS if m != model_id and folder(m) == folder(model_id)]
    needed = set()
    for sibling in siblings:
        # A sibling is in use if any file that only it needs is here.
        if on_disk(sibling, files(sibling).keys() - files(model_id).keys()):
            needed |= files(sibling).keys()
    own = files(model_id).keys() - {path for s in siblings for path in files(s)}
    if siblings and not on_disk(model_id, own) and needed:
        return []
    return on_disk(model_id, files(model_id).keys() - needed)


_DESCRIBED = ("name", "about", "best_for", "skills", "requires", "license", "output")


def describe(model_id: str) -> dict:
    model = MODELS[model_id]
    return (
        {"id": model_id}
        | {k: model[k] for k in _DESCRIBED}
        | {"adjustable": model.get("adjustable", True)}
    )  # has prompt strength and variety
