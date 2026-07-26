# -*- coding: utf-8 -*-
"""Persisted user settings.

A flat JSON file. Writes go through a temporary file and a replace, so a
crash mid-save cannot leave a truncated config behind — the old one survives.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from . import CONFIG_PATH

DEFAULTS: dict[str, Any] = {
    "language": None,          # None -> detect from the OS on first run
    "theme": "dark",
    "engine_path": None,       # explicit ComfyUI location, if the user picked one
    "engine_port": 8188,
    "backend": None,           # override for the auto-detected GPU backend
    "last_model": None,
    "last_size": "1024x1024",
    "last_steps": 24,
    "negative": "",
    # Escape hatch for engine flags this app does not expose. The one most
    # likely to be wanted is ["--enable-dynamic-vram"], which upstream
    # recommends for memory trouble on non-NVIDIA cards, where ComfyUI leaves
    # dynamic VRAM off by default.
    "extra_engine_args": [],
}


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else CONFIG_PATH
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(stored, dict):
            # Unknown keys are kept: a config written by a newer version should
            # survive a downgrade instead of being silently dropped.
            self._data.update(stored)

    def save(self) -> bool:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp, self.path)
            return True
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return False

    # dict-ish access, so callers read like cfg["theme"]

    def __getitem__(self, key: str) -> Any:
        return self._data.get(key, DEFAULTS.get(key))

    def __setitem__(self, key: str, value: Any) -> None:
        self._data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        value = self._data.get(key, DEFAULTS.get(key, default))
        return default if value is None and default is not None else value

    def set(self, key: str, value: Any, *, save: bool = True) -> None:
        self._data[key] = value
        if save:
            self.save()

    def as_dict(self) -> dict[str, Any]:
        return dict(self._data)
