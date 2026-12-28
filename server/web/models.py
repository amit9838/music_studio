"""API for managing models: download, mount, unmount and delete."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import studio
from ..jobs import queue
from ..model import download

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
    return studio.models()


@router.put("/active")
def set_active(choice: ActiveModel) -> dict:
    """Choose this model for new clips and mount it."""
    return _attempt(studio.choose_model, choice.id)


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
    return _attempt(studio.delete_model, model_id)
