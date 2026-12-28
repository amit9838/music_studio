"""Settings from config.toml, and the folders the app uses."""

import os
import sys
import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parent.parent
# How to start Python from this folder, for the commands that messages suggest.
PYTHON = r".venv\Scripts\python" if sys.platform == "win32" else ".venv/bin/python"
VERSION: str = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class WebConfig(_Section):
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    start_mcp: bool = False

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"


class PathsConfig(_Section):
    models: Path = Path("models")
    data: Path = Path("data")


class GenerationConfig(_Section):
    default_seconds: float = Field(10, ge=1)
    max_seconds: float = Field(30, ge=1)
    guidance: float = Field(3.0, ge=1, le=10)
    temperature: float = Field(1.0, ge=0.1, le=2)
    threads: int = Field(4, ge=1)
    idle_unload_seconds: float = Field(300, gt=0)


class Config(_Section):
    web: WebConfig = WebConfig()
    paths: PathsConfig = PathsConfig()
    generation: GenerationConfig = GenerationConfig()


def _load() -> Config:
    # Tests point this variable at a temporary config file.
    file = Path(os.environ.get("MUSIC_STUDIO_CONFIG", ROOT / "config.toml"))
    return Config.model_validate(tomllib.loads(file.read_text("utf-8")))


CONFIG = _load()
WEB = CONFIG.web
GEN = CONFIG.generation
MODELS_DIR = ROOT / CONFIG.paths.models
DATA_DIR = ROOT / CONFIG.paths.data
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
