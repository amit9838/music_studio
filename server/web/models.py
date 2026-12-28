"""API for managing models: download, mount, unmount and delete."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..jobs import queue
from ..logs import log
from ..model import catalog, download

router = APIRouter(prefix="/api/models")


class ActiveModel(BaseModel):
    id: str


def _attempt(action: Callable[..., None], *args: str) -> dict:
    try:
        action(*args)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return models()


@router.get("")
def models() -> dict:
    active = catalog.active()
    return download.state() | {
        "active": active,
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


@router.put("/active")
def set_active(choice: ActiveModel) -> dict:
    """Choose this model for new clips and mount it."""
    _attempt(catalog.set_active, choice.id)
    log.info("Active model: %s", choice.id)
    return _attempt(queue.mount, choice.id)


@router.post("/unmount")
def unmount() -> dict:
    return _attempt(queue.unmount)


@router.post("/cancel-download")
def cancel_download() -> dict:
    return _attempt(download.cancel)


@router.post("/{model_id}/download", status_code=202)
def start_download(model_id: str) -> dict:
    return _attempt(download.start, model_id)


@router.delete("/{model_id}")
def delete(model_id: str) -> dict:
    if queue.uses(model_id):
        raise HTTPException(409, "This model is making a clip. Try again when it finishes.")
    mount = queue.mount_state()
    if mount["next"] == model_id or (mount["state"], mount["model"]) == ("mounting", model_id):
        raise HTTPException(409, "This model is starting. Try again in a moment.")
    if queue.loaded == model_id:
        _attempt(queue.unmount)
    return _attempt(download.delete, model_id)
