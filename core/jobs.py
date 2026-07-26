# -*- coding: utf-8 -*-
"""The generation queue: one job per prompt, run one at a time.

Runs on a worker thread and reports progress through a callback. The callback
is invoked from that thread, so a UI caller must marshal it onto its own loop.
"""
from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import NEGATIVE_DEFAULT
from .comfy import ComfyClient, ComfyError
from . import workflow

PENDING = "pending"
RUNNING = "running"
DONE = "done"
ERROR = "error"
CANCELLED = "cancelled"

#: How long to wait for one image before giving up (seconds).
JOB_TIMEOUT = 900.0
_POLL_INTERVAL = 1.5
#: Consecutive unreachable polls before calling the engine dead (~7 seconds).
_UNREACHABLE_LIMIT = 5


class JobCancelled(Exception):
    """Raised inside the worker when the user cancels the job being generated."""


@dataclass
class Job:
    id: int
    prompt: str
    negative: str = ""
    width: int = 1024
    height: int = 1024
    steps: int = 24
    #: Fixed seed, or ``None`` for a fresh random one each time.
    seed: int | None = None
    #: Seeds actually used, one per image. Recorded so a result can be
    #: reproduced — the single most useful thing to know about an image you like.
    seeds_used: list[int] = field(default_factory=list)
    #: Primary filename — what the queue shows and what a single-file
    #: architecture generates with.
    model: str = ""
    #: Role -> filename, for architectures that need more than one file.
    #: Empty means "just ``model``, as a checkpoint".
    files: dict[str, str] = field(default_factory=dict)
    architecture: str = "checkpoint"
    #: Guidance scale. ``None`` leaves the builder's own default alone.
    cfg: float | None = None
    count: int = 1
    linked: bool = True
    status: str = PENDING
    images: list[str] = field(default_factory=list)
    error: str = ""
    #: ``time.monotonic()`` when this job started running, for the elapsed clock.
    started_at: float | None = None

    @property
    def elapsed(self) -> float:
        return 0.0 if self.started_at is None else time.monotonic() - self.started_at


def safe_filename(name: str) -> str:
    """Reduce an engine-supplied name to a bare filename.

    The engine is local and trusted, but it is still the wrong place to take a
    path from: a name containing separators or ``..`` would let a write land
    outside the images folder. Keep the leaf, drop everything else.
    """
    leaf = Path(str(name).replace("\\", "/")).name
    leaf = leaf.strip().strip(".")
    cleaned = "".join(
        char for char in leaf if char.isalnum() or char in "-_. ()[]"
    ).strip()
    return cleaned or "image.png"


class JobRunner:
    """Owns the job list and the worker thread."""

    def __init__(
        self,
        client: ComfyClient,
        images_dir: Path,
        on_event: Callable[[str, object], None] | None = None,
    ) -> None:
        self.client = client
        self.images_dir = Path(images_dir)
        self.on_event = on_event or (lambda event, payload: None)
        self.jobs: list[Job] = []
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        #: Set to abandon the job being generated right now, without stopping
        #: the queue — distinct from :meth:`request_stop`.
        self._skip = threading.Event()
        self._counter = 0

    # ── queue management ─────────────────────────────────────────────────

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def stopping(self) -> bool:
        return self.running and self._stop.is_set()

    def add(self, prompts: list[str], **fields) -> list[Job]:
        created = []
        for prompt in prompts:
            self._counter += 1
            job = Job(id=self._counter, prompt=prompt, **fields)
            self.jobs.append(job)
            created.append(job)
        self._emit("queue", None)
        return created

    def pending_count(self) -> int:
        return sum(1 for job in self.jobs if job.status == PENDING)

    def remove(self, job_id: int) -> bool:
        """Drop a single job, interrupting it first if it is the one running."""
        for index, job in enumerate(self.jobs):
            if job.id != job_id:
                continue
            if job.status == RUNNING:
                # Tell the engine to stop before dropping the row, or it would
                # keep working on an image with nowhere to go.
                self.cancel_current()
            del self.jobs[index]
            self._emit("queue", None)
            return True
        return False

    def cancel_current(self) -> bool:
        """Abandon the job being generated, and move on to the next one.

        Different from :meth:`request_stop`, which lets the current job finish
        and then stops the queue. This one interrupts the engine mid-image.
        """
        if not self.running:
            return False
        self._skip.set()
        self.client.interrupt()
        return True

    def clear_finished(self) -> None:
        self.jobs = [
            job for job in self.jobs if job.status not in (DONE, CANCELLED)
        ]
        self._emit("queue", None)

    def clear_all(self) -> None:
        if self.running:
            return
        self.jobs = []
        self._emit("queue", None)

    # ── worker ───────────────────────────────────────────────────────────

    def start(self) -> bool:
        if self.running or not self.pending_count():
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def request_stop(self) -> None:
        """Finish the current image, then stop. Does not kill mid-generation."""
        self._stop.set()
        self._emit("queue", None)

    def _emit(self, event: str, payload: object) -> None:
        try:
            self.on_event(event, payload)
        except Exception:
            # A broken listener must not take the queue down with it.
            pass

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                job = next((j for j in self.jobs if j.status == PENDING), None)
                if job is None:
                    break
                self._run_job(job)
        finally:
            # Anything still pending when we stop early is reported as such,
            # rather than silently looking like it is about to run.
            if self._stop.is_set():
                for job in self.jobs:
                    if job.status == PENDING:
                        job.status = CANCELLED
            self._emit("queue", None)
            self._emit("finished", None)

    def _run_job(self, job: Job) -> None:
        job.status = RUNNING
        job.error = ""
        job.started_at = time.monotonic()
        self._emit("queue", None)

        self._skip.clear()
        job.seeds_used = []
        base_seed = job.seed if job.seed is not None else random.randint(0, 10**9)
        try:
            for index in range(max(1, job.count)):
                if self._stop.is_set() and index:
                    break
                if job.count == 2 and job.linked:
                    seed = base_seed
                elif index == 0:
                    seed = base_seed
                else:
                    # A fixed seed still has to differ between the two images of
                    # an unlinked pair, or they come out identical.
                    seed = (
                        base_seed + index
                        if job.seed is not None
                        else random.randint(0, 10**9)
                    )
                job.seeds_used.append(seed)
                prompt = job.prompt
                if job.count == 2:
                    # Two takes on one scene: a wide establishing shot and a
                    # close-up. With a shared seed they stay recognisably the
                    # same subject.
                    prompt += (
                        ", wide cinematic shot" if index == 0 else ", close-up shot"
                    )

                tuning = {} if job.cfg is None else {"cfg": job.cfg}
                graph = workflow.build(
                    job.architecture,
                    prompt=prompt,
                    negative=job.negative or NEGATIVE_DEFAULT,
                    width=job.width,
                    height=job.height,
                    steps=job.steps,
                    seed=seed,
                    files=job.files or {"checkpoint": job.model},
                    **tuning,
                )
                path = self._generate(graph)
                job.images.append(str(path))
                self._emit("image", str(path))
                self._emit("queue", None)
            job.status = DONE
        except JobCancelled:
            job.status = CANCELLED
        except TimeoutError:
            job.status = ERROR
            job.error = "timeout"
        except ComfyError as exc:
            job.status = ERROR
            job.error = str(exc)[:160]
        except Exception as exc:  # keep the queue alive on unexpected failures
            job.status = ERROR
            job.error = f"{type(exc).__name__}: {exc}"[:160]
        self._emit("queue", None)

    def _generate(self, graph: dict) -> Path:
        prompt_id = self.client.submit(graph)
        deadline = time.monotonic() + JOB_TIMEOUT
        unreachable = 0

        while time.monotonic() < deadline:
            time.sleep(_POLL_INTERVAL)
            if self._skip.is_set():
                raise JobCancelled
            state, image = self.client.outcome(prompt_id)

            if state == "done" and image:
                return self._save(image)
            if state == "error":
                raise ComfyError("engine reported a failure")
            if state == "unreachable":
                # A few consecutive misses, not one: a busy engine can drop a
                # poll. A dead one never comes back.
                unreachable += 1
                if unreachable >= _UNREACHABLE_LIMIT:
                    raise ComfyError("engine stopped responding")
            else:
                unreachable = 0
        raise TimeoutError


    def _save(self, image: dict) -> Path:
        filename = safe_filename(image.get("filename", ""))
        blob = self.client.image_bytes(
            image.get("filename", ""),
            image.get("subfolder", ""),
            image.get("type", "output"),
        )
        self.images_dir.mkdir(parents=True, exist_ok=True)
        target = self.images_dir / filename

        # The engine numbers its own files, but a fresh install restarts that
        # counter and would overwrite earlier work. Never clobber.
        if target.exists():
            stem, suffix = target.stem, target.suffix
            counter = 2
            while target.exists():
                target = self.images_dir / f"{stem}-{counter}{suffix}"
                counter += 1

        target.write_bytes(blob)
        return target
