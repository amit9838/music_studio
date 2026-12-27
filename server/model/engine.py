"""Loads a model with the code that runs it."""

from collections.abc import Callable
from typing import Protocol

import numpy as np

from ..config import GEN
from . import catalog


class Model(Protocol):
    """What the job queue needs from every model."""

    sample_rate: int

    def generate(
        self,
        prompt: str,
        seconds: float = 10,
        seed: int = 0,
        guidance: float = 3.0,
        temperature: float = 1.0,
        progress: Callable[[float], None] | None = None,
    ) -> np.ndarray:
        """Return float32 audio, shaped (samples,) or (samples, channels)."""

    def close(self) -> None:
        """Free the model's memory."""


def load(model_id: str) -> Model:
    folder, model = catalog.folder(model_id), catalog.MODELS[model_id]
    # Imported here so that only the libraries of the chosen model are needed.
    if model["engine"] == "magenta":
        from .magenta import Magenta

        return Magenta(folder)
    if model["engine"] == "stable_audio":
        from .stable_audio import StableAudio

        return StableAudio(folder)
    from .musicgen import MusicGen

    return MusicGen(folder, model["decoder"], threads=GEN.threads)
