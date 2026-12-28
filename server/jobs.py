"""The generation queue shared by the web UI and MCP server."""

import random
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from queue import Empty, Queue
from typing import Any

import numpy as np
import soundfile as sf

from . import clients, library
from .config import AUDIO_DIR, DATA_DIR, GEN, PYTHON, ROOT
from .lock import FileLock
from .logs import log, source
from .model import catalog, engine

MAX_PROMPT = 500
MAX_SEED = 2**31 - 1
UNFINISHED = ("queued", "running")


@dataclass
class Job:
    """One clip to make. The queue's thread changes status, progress and the results."""

    prompt: str
    seconds: float
    seed: int
    guidance: float
    temperature: float
    model: str
    source: str | None = None  # who asked, for the log: web or mcp
    client: str | None = None  # the MCP client that asked, if any
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created: float = field(default_factory=time.time)
    status: str = "queued"  # then running, and done, failed or cancelled
    progress: int = 0  # percent
    cancelling: bool = False
    error: str | None = None
    file: str | None = None
    path: str | None = None
    took_seconds: float | None = None

    @property
    def unfinished(self) -> bool:
        return self.status in UNFINISHED

    def public(self) -> dict[str, Any]:
        """What clients see: every field except those that are not set."""
        return {key: value for key, value in asdict(self).items() if value is not None}


class Cancelled(Exception):
    """The user cancelled this job."""


def _check_range(name: str, value: float, low: float, high: float) -> None:
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low:.10g} and {high:.10g}")


class JobQueue:
    """Runs one generation at a time on a background thread."""

    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self.loaded: str | None = None  # id of the model in memory
        self._model: engine.Model | None = None
        self._step = ("unmounted", None)  # what is happening, and to which model
        self._next: str | None = None  # model waiting to be mounted
        self._mount_error: str | None = None
        self._events: dict[str, threading.Event] = {}
        # A job to run, the id of a model to mount, or None to unmount.
        self._pending: Queue[Job | str | None] = Queue()
        self._start_lock = threading.Lock()
        # Called with the unfinished jobs whenever one of them changes.
        self.on_change: Callable[[list[Job]], None] | None = None
        self._change_lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def submit(
        self,
        prompt: str,
        seconds: float | None = None,
        seed: int | None = None,
        guidance: float | None = None,
        temperature: float | None = None,
        model: str | None = None,
    ) -> Job:
        """Queue a clip, with the model in use unless another is named.

        Raises ValueError if a setting is out of range or the model is not ready.
        """
        prompt = prompt.strip()
        seconds = GEN.default_seconds if seconds is None else seconds
        seed = random.randrange(MAX_SEED + 1) if seed is None else seed
        guidance = GEN.guidance if guidance is None else guidance
        temperature = GEN.temperature if temperature is None else temperature
        if not 1 <= len(prompt) <= MAX_PROMPT:
            raise ValueError(f"prompt must be 1 to {MAX_PROMPT} characters")
        _check_range("seconds", seconds, 1, GEN.max_seconds)
        _check_range("seed", seed, 0, MAX_SEED)
        _check_range("guidance", guidance, 1, 10)
        _check_range("temperature", temperature, 0.1, 2)
        if model is not None:
            catalog.check(model)
            if reason := catalog.problem(model):
                raise ValueError(f"{reason}. The user can set it up on the Models page.")
        model_id = model or catalog.active()
        if catalog.problem(model_id):
            raise ValueError(
                "No music model is ready. Use the Models page in the web UI, or run "
                f'"{PYTHON} main.py download" in {ROOT}'
            )
        job = Job(
            prompt=prompt,
            seconds=seconds,
            seed=seed,
            guidance=guidance,
            temperature=temperature,
            model=model_id,
            source=source.get(),
            client=clients.current.get(),
        )
        self.jobs[job.id] = job
        self._events[job.id] = threading.Event()
        self._changed()
        self._enqueue(job)
        log.info("%s queued: %gs, %s, seed %s, %r", job.id, seconds, model_id, seed, prompt)
        return job

    def _changed(self) -> None:
        if self.on_change:
            with self._change_lock:
                self.on_change([j for j in list(self.jobs.values()) if j.unfinished])

    def _enqueue(self, item: Job | str | None) -> None:
        self._pending.put(item)
        with self._start_lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()

    def wait(self, job_id: str, timeout: float) -> Job:
        self._events[job_id].wait(timeout)
        return self.jobs[job_id]

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or not job.unfinished:
            return False
        job.cancelling = True
        return True

    def remove(self, job_id: str) -> None:
        """Cancel an unfinished job, or dismiss a failed one."""
        job = self.jobs.get(job_id)
        if job and job.status == "failed":
            del self.jobs[job_id]
        elif not self.cancel(job_id):
            raise ValueError(f"No unfinished or failed job has the id {job_id!r}")

    def shown(self) -> list[Job]:
        """Unfinished and failed jobs, oldest first."""
        return [j for j in list(self.jobs.values()) if j.unfinished or j.status == "failed"]

    def uses(self, model_id: str) -> bool:
        """Whether an unfinished job needs this model."""
        return any(j.model == model_id and j.unfinished for j in list(self.jobs.values()))

    def mount_state(self) -> dict:
        """The step is mounted, unmounting, mounting or unmounted."""
        step, model_id = self._step
        return {
            "state": step,
            "model": model_id,
            "next": self._next,
            "error": self._mount_error,
        }

    def mount(self, model_id: str) -> None:
        """Put this model in memory, after any clips already queued. The old one goes first."""
        if reason := catalog.problem(model_id):
            raise ValueError(reason)
        self._mount_error = None
        self._next = model_id
        self._enqueue(model_id)

    def unmount(self) -> None:
        """Free the model's memory now instead of waiting for the idle timeout."""
        if any(self.uses(m) for m in catalog.MODELS):
            raise ValueError("A clip is being made. Try again when it finishes.")
        self._next = None
        self._enqueue(None)

    def _work(self) -> None:
        while True:
            try:
                item = self._pending.get(timeout=GEN.idle_unload_seconds if self._model else None)
            except Empty:
                item = None
            if item is None:  # idle for a while, or asked to unmount
                self._release_model()
            elif isinstance(item, str):
                self._mount(item)
            else:
                self._run(item)

    def _mount(self, model_id: str) -> None:
        if model_id != self._next:
            return  # another model was chosen since, or this one is already done
        try:
            self._load_model(model_id)
        except Exception as exc:
            self._mount_error = f"{type(exc).__name__}: {exc}"
            log.exception("Could not mount %s", model_id)
        if self._next == model_id:
            self._next = None

    def _run(self, job: Job) -> None:
        token = source.set(job.source)
        try:
            with self._turn(job):
                job.status = "running"
                self._changed()
                self._load_model(job.model)
                log.info("%s generating", job.id)
                self._generate(job)
            job.status = "done"
            log.info("%s done in %ss: %s", job.id, job.took_seconds, job.file)
        except Cancelled:
            job.status = "cancelled"
            log.info("%s cancelled", job.id)
        except Exception as exc:
            job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"
            log.exception("%s failed", job.id)
        finally:
            self._changed()
            source.reset(token)
            self._events[job.id].set()

    @contextmanager
    def _turn(self, job: Job) -> Iterator[None]:
        """Wait until no other process is generating: the web UI and MCP server take turns."""
        with FileLock(DATA_DIR / ".generate.lock") as lock:
            while True:
                self._check(job)
                if lock.acquire():
                    break
                time.sleep(0.5)
            yield

    def _load_model(self, model_id: str) -> None:
        if self.loaded == model_id:
            return
        self._release_model()  # free the old model before loading another
        self._step = ("mounting", model_id)
        started = time.monotonic()
        try:
            self._model = engine.load(model_id)
        except Exception:
            self._step = ("unmounted", None)
            raise
        self.loaded = model_id
        self._mount_error = None
        self._step = ("mounted", model_id)
        log.info("Model mounted in %.1fs: %s", time.monotonic() - started, model_id)

    def _release_model(self) -> None:
        if self._model:
            self._step = ("unmounting", self.loaded)
            self._model.close()
            log.info("Model unmounted: %s", self.loaded)
        self._model = self.loaded = None
        self._step = ("unmounted", None)

    @staticmethod
    def _check(job: Job) -> None:
        if job.cancelling:
            raise Cancelled

    def _generate(self, job: Job) -> None:
        def progress(fraction: float) -> None:
            self._check(job)
            percent = round(fraction * 100)
            if percent != job.progress:
                job.progress = percent
                self._changed()

        started = time.monotonic()
        audio = self._model.generate(
            job.prompt,
            job.seconds,
            seed=job.seed,
            guidance=job.guidance,
            temperature=job.temperature,
            progress=progress,
        )
        peak = float(np.abs(audio).max())
        if peak > 0.99:
            audio = audio * (0.99 / peak)
        slug = re.sub(r"[^a-z0-9]+", "-", job.prompt.lower())[:40].strip("-") or "music"
        job.file = f"{slug}-{job.id}.wav"
        job.path = str(AUDIO_DIR / job.file)
        try:
            sf.write(job.path, audio, self._model.sample_rate)
            job.took_seconds = round(time.monotonic() - started, 1)
            library.add_track(job.public())
        except BaseException:
            Path(job.path).unlink(missing_ok=True)  # leave no file without a library entry
            raise


# One queue and one loaded model per process.
queue = JobQueue()
