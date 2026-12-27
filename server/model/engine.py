"""Loads a model with the code that runs it."""
from ..config import GEN
from . import catalog


def load(model_id):
    folder, model = catalog.folder(model_id), catalog.MODELS[model_id]
    if model["engine"] == "magenta":
        from .magenta import Magenta
        return Magenta(folder)
    from .musicgen import MusicGen
    return MusicGen(folder, model["decoder"], threads=GEN["threads"])
