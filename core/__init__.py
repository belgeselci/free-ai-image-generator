# -*- coding: utf-8 -*-
"""Engine-facing logic, with no Tkinter anywhere in it.

Everything in this package must stay importable without a display, so the
pieces can be exercised from a terminal or a test.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "Free AI Image Generator"
#: Short form for places that want a token rather than a title: user agents,
#: filenames, a window title on a narrow screen.
APP_SLUG = "free-ai-image-generator"
VERSION = "2.0.0"

#: Repository / install root — the directory holding app.py.
BASE_DIR = Path(__file__).resolve().parent.parent

#: Generated images. Flat on purpose: one folder the user can open and browse.
IMAGES_DIR = Path(os.environ.get("RENDER_IMAGES_DIR") or (BASE_DIR / "images"))

#: Per-user state. Never committed (see .gitignore).
CONFIG_PATH = Path(os.environ.get("RENDER_CONFIG") or (BASE_DIR / "config.json"))

#: Where the setup wizard puts ComfyUI when it installs it itself.
ENGINE_DIR = Path(os.environ.get("RENDER_ENGINE_DIR") or (BASE_DIR / "engine"))

#: Data files that describe install recipes, editable without touching code.
BACKENDS_PATH = BASE_DIR / "backends.json"
MODELS_PATH = BASE_DIR / "models.json"

DEFAULT_ENGINE_PORT = 8188
DEFAULT_ENGINE_HOST = "127.0.0.1"

NEGATIVE_DEFAULT = (
    "blurry, low quality, watermark, deformed, ugly, bad anatomy, "
    "text, signature, oversaturated"
)

SOURCE_URL = "https://github.com/belgeselci/free-ai-image-generator"
