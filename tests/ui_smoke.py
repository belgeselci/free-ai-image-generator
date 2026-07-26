#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Builds every tab, in every language, in both themes, then exits.

Needs a display, which is why it is separate from ``tests/smoke.py``. Catches
the mistakes that only appear when widgets are actually constructed: a bad
``pack`` reference, a missing translation key reaching a label, a colour name
that is not in the palette.

Run with::

    python -m tests.ui_smoke
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
else:  # pragma: no cover
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Keep the real config and image folder out of it.
_scratch = tempfile.mkdtemp(prefix="render-ui-smoke-")
os.environ["RENDER_CONFIG"] = str(Path(_scratch) / "config.json")
os.environ["RENDER_IMAGES_DIR"] = str(Path(_scratch) / "images")

import tkinter as tk  # noqa: E402

import i18n  # noqa: E402

TABS = ("generate", "queue", "gallery", "setup", "guide", "about")


def main() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"no display available: {exc}")
        return 0  # not a failure on a headless machine

    from ui.main_window import MainWindow

    root.withdraw()  # build it all without flashing a window on screen

    failures: list[str] = []
    window = MainWindow(root)

    for theme_name in ("dark", "light"):
        if window.theme.name != theme_name:
            window.theme = window.theme.__class__(theme_name)
            window.rebuild()
        for code in sorted(i18n.available_languages()):
            i18n.set_language(code)
            window.rebuild()
            for tab in TABS:
                try:
                    window.show_tab(tab)
                    root.update_idletasks()
                    root.update()
                except Exception as exc:
                    failures.append(f"{theme_name}/{code}/{tab}: {type(exc).__name__}: {exc}")
            print(f"  ok   {theme_name} · {code} · {len(TABS)} tabs built")

    # Exercise the queue renderer with real rows, including a failed one.
    window.runner.add(
        ["a red fox on wet asphalt", "a lighthouse in fog"],
        negative="",
        width=1024,
        height=1024,
        steps=20,
        model="test.safetensors",
        architecture="checkpoint",
        count=2,
        linked=True,
    )
    window.runner.jobs[1].status = "error"
    window.runner.jobs[1].error = "engine reported a failure"
    try:
        window.show_tab("queue")
        root.update()
        print("  ok   queue renders populated rows")
    except Exception as exc:
        failures.append(f"queue rows: {type(exc).__name__}: {exc}")

    root.destroy()

    print(f"\n{len(failures)} failed")
    for failure in failures:
        print(f"  - {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
