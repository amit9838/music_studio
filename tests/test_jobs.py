import pytest
from conftest import wait_for

from server import library, studio
from server.config import AUDIO_DIR
from server.jobs import queue
from server.model import catalog


def test_public_view_leaves_out_unset_results(ready):
    job = queue.submit("slow piano", 1)
    assert {"file", "path", "error", "took_seconds"}.isdisjoint(job.public())
    assert queue.wait(job.id, 5).public()["file"].endswith(".wav")


def test_remove_cancels_or_dismisses(ready):
    slow = queue.submit("slow piano", 1)
    queue.remove(slow.id)
    assert queue.wait(slow.id, 5).status == "cancelled"
    failed = queue.wait(queue.submit("explode", 1).id, 5)
    assert failed in queue.shown()
    queue.remove(failed.id)
    assert failed.id not in queue.jobs
    with pytest.raises(ValueError, match="No unfinished or failed job"):
        queue.remove(slow.id)


def test_a_clip_that_cannot_be_saved_leaves_no_file(ready, monkeypatch):
    def broken(track):
        raise OSError("disk full")

    monkeypatch.setattr(library, "add_track", broken)
    job = queue.wait(queue.submit("calm piano", 1).id, 5)
    assert (job.status, job.error) == ("failed", "OSError: disk full")
    assert not list(AUDIO_DIR.glob("*.wav"))


def test_model_in_use_cannot_be_deleted(ready):
    job = queue.submit("slow piano", 1)
    with pytest.raises(ValueError, match="making a clip"):
        studio.delete_model("small-8bit")
    queue.wait(job.id, 5)
    wait_for(lambda: queue.loaded == "small-8bit")
    studio.delete_model("small-8bit")
    assert not catalog.installed("small-8bit")
    wait_for(lambda: queue.loaded is None)


def test_unknown_model_is_refused():
    with pytest.raises(ValueError, match="Unknown model"):
        studio.delete_model("nope")
    with pytest.raises(ValueError, match="Unknown model"):
        studio.choose_model("nope")
