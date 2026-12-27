"""The prompt guide, filled in for the model in use."""

from .config import GEN, ROOT
from .model import catalog


def prompt_guide() -> str:
    model = catalog.describe(catalog.active())
    values = {
        "model": model["name"],
        "skills": "; ".join(model["skills"]),
        "output": model["output"],
        "license": f"{model['license']['name']}. {model['license']['note']}",
        "max_seconds": f"{GEN.max_seconds:g}",
        "default_seconds": f"{GEN.default_seconds:g}",
    }
    text = (ROOT / "prompt_guide.md").read_text()
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text
