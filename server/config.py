"""Settings from config.toml, and the folders the app uses."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "config.toml").read_text())
WEB = CONFIG["web"]
GEN = CONFIG["generation"]
MODEL_DIR = ROOT / CONFIG["paths"]["model"]
DATA_DIR = ROOT / CONFIG["paths"]["data"]
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def prompt_guide():
    text = (ROOT / "prompt_guide.md").read_text()
    for key in ("max_seconds", "default_seconds"):
        text = text.replace("{" + key + "}", str(GEN[key]))
    return text
