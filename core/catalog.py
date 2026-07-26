# -*- coding: utf-8 -*-
"""Reads ``models.json`` and reports what this build can actually install."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from . import MODELS_PATH, backends, workflow


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    try:
        loaded = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def installable() -> list[dict]:
    """Models with a workflow builder and no platform objection.

    A model is only offered when we can both fetch it and generate with it.
    Listing one we cannot run would fail after a multi-gigabyte download.
    """
    supported = set(workflow.supported())
    system = backends.os_key()
    out = []
    for entry in _data().get("models") or []:
        if entry.get("graph") not in supported:
            continue
        if system in (entry.get("not_on") or []):
            continue
        out.append(entry)
    return out


def candidates() -> list[dict]:
    """Researched models that still need a workflow builder."""
    return list(_data().get("candidates") or [])


def default() -> dict | None:
    models = installable()
    if not models:
        return None
    return next((m for m in models if m.get("recommended")), models[0])


def by_id(model_id: str) -> dict | None:
    return next((m for m in installable() if m.get("id") == model_id), None)


def download_mb(model: dict) -> int:
    listed = model.get("download_mb")
    if listed:
        return int(listed)
    return sum(int(entry.get("size_mb") or 0) for entry in model.get("files") or [])
