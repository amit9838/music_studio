import threading

import pytest
from conftest import FakeModel, ToolFailed, call, install, wait_for

from server.jobs import queue
from server.model import engine


@pytest.fixture
def gated(monkeypatch):
    """Models that finish mounting and unmounting only when told to, and a record of the order."""
    gates = {"load": threading.Event(), "close": threading.Event()}
    events = []

    class Gated(FakeModel):
        def __init__(self, model_id):
            self.id = model_id

        def close(self):
            gates["close"].wait(5)
            events.append(f"close {self.id}")

    def load(model_id):
        gates["load"].wait(5)
        events.append(f"load {model_id}")
        return Gated(model_id)

    monkeypatch.setattr(engine, "load", load)
    install("small-8bit")
    install("small-4bit")
    yield gates, events
    for gate in gates.values():
        gate.set()


def is_at(state, model):
    def check():
        now = queue.mount_state()
        return (now["state"], now["model"]) == (state, model)

    return check


def choose(client, model_id):
    return call(client, "choose_model", id=model_id)


def test_switching_shows_each_step(client, gated):
    gates, events = gated
    assert call(client, "studio_status")["models"]["mount"]["state"] == "unmounted"
    choose(client, "small-8bit")
    wait_for(is_at("mounting", "small-8bit"))
    with pytest.raises(ToolFailed, match="starting"):
        call(client, "delete_model", id="small-8bit")
    gates["load"].set()
    wait_for(is_at("mounted", "small-8bit"))
    choose(client, "small-4bit")
    wait_for(is_at("unmounting", "small-8bit"))
    gates["load"].clear()
    gates["close"].set()
    wait_for(is_at("mounting", "small-4bit"))
    gates["load"].set()
    wait_for(is_at("mounted", "small-4bit"))
    assert events == ["load small-8bit", "close small-8bit", "load small-4bit"]


def test_last_choice_wins(client, gated):
    gates, events = gated
    for model_id in ("small-8bit", "small-4bit", "small-8bit", "small-4bit"):
        choose(client, model_id)
    for gate in gates.values():
        gate.set()
    wait_for(lambda: is_at("mounted", "small-4bit")() and not queue.mount_state()["next"])
    assert events[-1] == "load small-4bit"


def test_switch_waits_for_the_clip(client, ready):
    install("small-4bit")
    job = queue.submit("slow song", 1)
    wait_for(lambda: job.status == "running")
    choose(client, "small-4bit")
    with pytest.raises(ToolFailed, match="A clip is being made"):
        call(client, "stop_model")
    assert queue.wait(job.id, 5).status == "done"
    assert job.model == "small-8bit"
    wait_for(is_at("mounted", "small-4bit"))


def test_failed_mount_is_reported(client, ready, monkeypatch):
    def broken(model_id):
        raise RuntimeError("bad file")

    monkeypatch.setattr(engine, "load", broken)
    choose(client, "small-8bit")
    wait_for(lambda: queue.mount_state()["error"])
    mount = call(client, "studio_status")["models"]["mount"]
    assert mount == {
        "state": "unmounted",
        "model": None,
        "next": None,
        "error": "RuntimeError: bad file",
    }
