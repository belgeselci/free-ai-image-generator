#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Free AI Image Generator — entry point.

Run with::

    python app.py

Nothing needs installing first: the app uses only the standard library, and
everything it needs beyond that (the engine, PyTorch, a model) is fetched from
its own Setup tab.
"""
from __future__ import annotations

import sys
from pathlib import Path

MIN_PYTHON = (3, 10)


def main() -> int:
    if sys.version_info[:2] < MIN_PYTHON:
        running = ".".join(str(part) for part in sys.version_info[:3])
        wanted = ".".join(str(part) for part in MIN_PYTHON)
        print(
            f"Free AI Image Generator needs Python {wanted} or newer; "
            f"this is {running}.",
            file=sys.stderr,
        )
        return 1

    # Allow launching by absolute path from any working directory.
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    try:
        import tkinter  # noqa: F401
    except ImportError:
        print(
            "Tkinter is missing.\n"
            "  Debian/Ubuntu : sudo apt install python3-tk\n"
            "  Fedora        : sudo dnf install python3-tkinter\n"
            "  Arch          : sudo pacman -S tk\n"
            "  macOS/Windows : reinstall Python and keep the Tcl/Tk option",
            file=sys.stderr,
        )
        return 1

    from ui.main_window import run

    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
