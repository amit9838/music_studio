"""Prompt guides: one text per kind of model, filled in with that model's details."""

from .config import GEN, ROOT
from .model import catalog


def prompt_guide(model_id: str | None = None) -> str:
    """The guide for this model, or for the one in use."""
    model_id = model_id or catalog.active()
    catalog.check(model_id)
    model = catalog.describe(model_id)
    values = {
        "model": model["name"],
        "skills": "; ".join(model["skills"]),
        "output": model["output"],
        "license": f"{model['license']['name']}. {model['license']['note']}",
        "max_seconds": f"{GEN.max_seconds:g}",
        "default_seconds": f"{GEN.default_seconds:g}",
    }
    text = (ROOT / "prompt_guides" / f"{catalog.MODELS[model_id]['engine']}.md").read_text("utf-8")
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text
