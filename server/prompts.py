"""The prompt guide, filled in for the model in use."""
from .config import GEN, ROOT
from .model import catalog


def prompt_guide():
    model = catalog.describe(catalog.active())
    values = {
        "model": model["name"],
        "skills": "; ".join(model["skills"]),
        "output": model["output"],
        "license": f"{model['license']['name']}. {model['license']['note']}",
        "max_seconds": GEN["max_seconds"],
        "default_seconds": GEN["default_seconds"],
    }
    text = (ROOT / "prompt_guide.md").read_text()
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text
