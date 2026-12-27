"""Settings from config.toml, and the folders the app uses."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "config.toml").read_text())
WEB = CONFIG["web"]
GEN = CONFIG["generation"]
MODELS_DIR = ROOT / CONFIG["paths"]["models"]
DATA_DIR = ROOT / CONFIG["paths"]["data"]
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
