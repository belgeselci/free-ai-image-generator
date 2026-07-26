#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end test through the UI layer, against a real engine.

Unlike ``tests/smoke.py`` and ``tests/ui_smoke.py`` this needs an engine running
with at least one model installed, so it is not part of the default suite. It
skips cleanly (exit 0) when there is nothing to talk to.

What it covers that the other two cannot: the wiring between the tabs and the
core. The dropdown resolving to a :class:`~core.catalog.ModelChoice`, that choice
reaching a job with the right architecture and files, the queue starting from its
own button, and the gallery's new-image hook firing. A generation driven straight
through ``JobRunner`` exercises none of that.

Run with::

    python -m tests.live

Writes its image to a temporary folder, not your gallery, and uses a throwaway
config so your remembered model and prompt survive.
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    # line_buffering matters here: this test spends minutes generating, and a
    # redirected run would otherwise show nothing at all until it exits.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
else:  # pragma: no cover
    sys.stdout = io.TextIOWrapper(
        sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True
    )

_scratch = tempfile.mkdtemp(prefix="render-live-")
os.environ["RENDER_CONFIG"] = str(Path(_scratch) / "config.json")
os.environ["RENDER_IMAGES_DIR"] = str(Path(_scratch) / "images")

import tkinter as tk  # noqa: E402

PROMPT = "a red fox on wet asphalt at night, neon reflections, cinematic"
MODELS_TIMEOUT = 90.0
GENERATE_TIMEOUT = 900.0

_failures: list[str] = []


def check(condition: bool, description: str) -> bool:
    print(f"  {'ok  ' if condition else 'FAIL'} {description}")
    if not condition:
        _failures.append(description)
    return bool(condition)


def pump(root: tk.Tk, seconds: float) -> None:
    """Let Tk process events for a while, the way a real session would."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        time.sleep(0.05)


def wait_for(root: tk.Tk, predicate, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        root.update()
        if predicate():
            return True
        time.sleep(0.2)
    return False


def main() -> int:
    try:
        return _run()
    finally:
        # Early returns below would otherwise leave the temp folder behind.
        shutil.rmtree(_scratch, ignore_errors=True)


def _run() -> int:
    from core.comfy import ComfyClient
    from core.config import Config

    port = int(Config()["engine_port"] or 8188)
    if not ComfyClient(port=port).alive(timeout=3):
        print(f"no engine answering on port {port} — skipping live test")
        return 0

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"no display available: {exc}")
        return 0

    from ui.main_window import MainWindow

    root.withdraw()
    window = MainWindow(root)

    print("waiting for the engine and its models")
    if not check(
        wait_for(root, lambda: bool(window.model_choices), MODELS_TIMEOUT),
        "the status poll finds at least one installed model",
    ):
        root.destroy()
        return 1

    # Prefer the cheapest model so this stays usable as a routine check.
    cheapest = min(
        window.model_choices, key=lambda c: c.default_steps or 999
    )
    print(f"       using {cheapest.label} ({cheapest.architecture})")

    print("\nGenerate tab")
    window.show_tab("generate")
    pump(root, 0.5)
    generate = window.tabs["generate"]

    generate._model.set(cheapest.label)
    generate._on_model_selected()
    pump(root, 0.2)
    check(
        generate._selected_choice() is not None
        and generate._selected_choice().key == cheapest.key,
        "the dropdown resolves back to the chosen model",
    )
    if cheapest.default_steps:
        check(
            generate._selected_steps() == cheapest.default_steps,
            f"selecting it applied its default step count ({cheapest.default_steps})",
        )

    generate._prompts.delete("1.0", "end")
    generate._prompts.insert("1.0", PROMPT)
    generate._add()
    pump(root, 0.3)

    jobs = window.runner.jobs
    if not check(len(jobs) == 1, f"the prompt became exactly one job (got {len(jobs)})"):
        root.destroy()
        return 1

    job = jobs[0]
    check(job.prompt == PROMPT, "the job carries the prompt text")
    check(
        job.architecture == cheapest.architecture,
        f"the job carries the model's architecture ({job.architecture})",
    )
    check(
        job.files == dict(cheapest.files),
        "the job carries the whole file mapping, not just a name",
    )
    check(window.current == "queue", "adding to the queue switches to the Queue tab")

    print("\nQueue tab")
    queue_tab = window.tabs["queue"]
    queue_tab._toggle()
    pump(root, 0.5)
    check(window.runner.running, "the queue's own button started the worker")

    print(f"       generating, up to {int(GENERATE_TIMEOUT)} s")
    finished = wait_for(root, lambda: not window.runner.running, GENERATE_TIMEOUT)
    check(finished, "generation finished within the timeout")
    check(job.status == "done", f"the job succeeded (status {job.status} {job.error})")
    check(len(job.images) == 1, f"one image was recorded (got {len(job.images)})")

    if job.images:
        produced = Path(job.images[0])
        check(produced.is_file(), f"the file exists on disk ({produced.name})")
        check(produced.stat().st_size > 50_000, "the file is a plausible size")

    print("\nGallery tab")
    window.show_tab("gallery")
    pump(root, 1.0)
    gallery = window.tabs["gallery"]
    check(
        any(str(p) in job.images for p in gallery._paths),
        "the new image reached the gallery",
    )
    check(bool(gallery._thumbs), "a thumbnail was built for it")

    root.destroy()

    print(f"\n{len(_failures)} failed")
    for failure in _failures:
        print(f"  - {failure}")
    return 1 if _failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
