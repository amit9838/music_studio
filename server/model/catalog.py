"""The models you can choose from, and which one is active."""
from ..config import DATA_DIR, MODEL_DIR

# Pinned version, so every install gets the same files.
BASE_URL = ("https://huggingface.co/Xenova/musicgen-small/resolve/"
            "6a8096dabfff72909ef5eae41461408e29ae20fd/")

# path: (bytes, sha256). All models use the shared files plus their own decoder.
SHARED = {
    "tokenizer.json":
        (2422191, "a45ba2af379e1d559dbbdf176bb6a338945019534a20e15e07d22bbd0a7544b3"),
    "onnx/encodec_decode_quantized.onnx":
        (59878565, "1b2a729fd329ad5390f209234c697f56c8d8f03ee6c273959b7adbccd2d4ac66"),
    "onnx/text_encoder_quantized.onnx":
        (110443015, "336afda84d24205409f20e71da691e5c21585e32aa86e3e38d73543ac6d481fc"),
}
DEFAULT = "small-8bit"
MODELS = {
    "small-8bit": {
        "name": "MusicGen Small 8-bit",
        "about": "The standard choice.",
        "decoder": "onnx/decoder_model_merged_quantized.onnx",
        "file": (428422300, "9dade5431ef5f3690cde7449d8e881b2d596d1ee5c6472752787d7d470d67091"),
    },
    "small-4bit": {
        "name": "MusicGen Small 4-bit",
        "about": "A smaller download with stronger compression. Clips may sound different or rougher.",
        "decoder": "onnx/decoder_model_merged_q4.onnx",
        "file": (302373739, "78915f801eb40fb323fa2362ffc97bdf05099eaf21b14f5441e13813ef5eef38"),
    },
}
_ACTIVE_FILE = DATA_DIR / "active_model"


def check(model_id):
    if model_id not in MODELS:
        raise ValueError(f"Unknown model {model_id!r}. Choose from: {', '.join(MODELS)}")


def files(model_id):
    model = MODELS[model_id]
    return SHARED | {model["decoder"]: model["file"]}


def local(path):
    return MODEL_DIR / path.rsplit("/", 1)[-1]


def partial(path):
    file = local(path)
    return file.with_name(file.name + ".part")


def size(file):
    try:
        return file.stat().st_size
    except FileNotFoundError:
        return 0


def has(path, expected):
    return size(local(path)) == expected


def installed(model_id):
    return all(has(path, expected) for path, (expected, _) in files(model_id).items())


def active():
    """The chosen model, or another installed one if the chosen one is missing."""
    try:
        chosen = _ACTIVE_FILE.read_text().strip()
    except FileNotFoundError:
        chosen = DEFAULT
    if chosen not in MODELS:
        chosen = DEFAULT
    return next((m for m in (chosen, *MODELS) if installed(m)), chosen)


def set_active(model_id):
    check(model_id)
    if not installed(model_id):
        raise ValueError("Download this model before using it")
    _ACTIVE_FILE.write_text(model_id)


def forget(model_id):
    """Go back to the default choice if this model was the chosen one."""
    if _ACTIVE_FILE.exists() and _ACTIVE_FILE.read_text().strip() == model_id:
        _ACTIVE_FILE.unlink()


def downloaded_bytes(model_id):
    return sum(expected if has(path, expected) else min(size(partial(path)), expected)
               for path, (expected, _) in files(model_id).items())


def removable(model_id):
    """Local files to delete with this model, keeping any that another model needs."""
    def own(m):
        decoder = MODELS[m]["decoder"]
        return [f for f in (local(decoder), partial(decoder)) if f.exists()]

    found = own(model_id)
    if not any(own(m) for m in MODELS if m != model_id):
        found += [f for path in SHARED for f in (local(path), partial(path)) if f.exists()]
    return found
