"""What the studio shows and does with its models, for both the MCP tools and the web page."""

from .jobs import queue
from .logs import log
from .model import catalog, download


def models() -> dict:
    """Every model with its download and setup state, the one in use, and what is in memory."""
    return download.state() | {
        "active": catalog.active(),
        "mount": queue.mount_state(),
        "models": [
            {
                **catalog.describe(model_id),
                "total": catalog.total_bytes(model_id),
                "done": catalog.downloaded_bytes(model_id),
                "installed": catalog.installed(model_id),
                "install": catalog.MODELS[model_id]["install"]
                if catalog.missing_libraries(model_id)
                else None,
                "blocked": catalog.unsuitable(model_id) or catalog.lacks_space(model_id),
                "frees": sum(catalog.size(f) for f in catalog.removable(model_id)),
            }
            for model_id in catalog.MODELS
        ],
    }


def choose_model(model_id: str) -> None:
    """Use this model for new clips, and put it in memory after any clips already queued."""
    catalog.set_active(model_id)
    log.info("Active model: %s", model_id)
    queue.mount(model_id)


def delete_model(model_id: str) -> None:
    """Delete a model's files, unless a clip needs it or it is starting."""
    catalog.check(model_id)
    if queue.uses(model_id):
        raise ValueError("This model is making a clip. Try again when it finishes.")
    mount = queue.mount_state()
    if mount["next"] == model_id or (mount["state"], mount["model"]) == ("mounting", model_id):
        raise ValueError("This model is starting. Try again in a moment.")
    if queue.loaded == model_id:
        queue.unmount()
    download.delete(model_id)
