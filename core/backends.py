# -*- coding: utf-8 -*-
"""Turn detected hardware into an install recipe, using ``backends.json``.

No install command is written in Python here on purpose — when a vendor moves
an index URL, only the JSON changes.
"""
from __future__ import annotations

import json
import platform
import sys
from functools import lru_cache
from typing import Any

from . import BACKENDS_PATH

CPU_BACKEND = "cpu"


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    try:
        loaded = json.loads(BACKENDS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"backends": {}}
    return loaded if isinstance(loaded, dict) else {"backends": {}}


def os_key() -> str:
    """``windows`` / ``linux`` / ``darwin`` — the keys used in backends.json."""
    return {"Windows": "windows", "Linux": "linux", "Darwin": "darwin"}.get(
        platform.system(), platform.system().lower()
    )


def all_backends() -> dict[str, dict]:
    backends = _data().get("backends", {})
    return backends if isinstance(backends, dict) else {}


def get(backend_id: str) -> dict:
    return all_backends().get(backend_id, {})


def exists(backend_id: str) -> bool:
    return backend_id in all_backends()


def select(gpu: dict) -> str:
    """Pick the backend id for a :func:`core.gpu.detect` result.

    Falls back to CPU rather than guessing: a wrong GPU backend fails after a
    multi-gigabyte download, while CPU merely runs slowly.
    """
    vendor = (gpu or {}).get("vendor")
    system = os_key()

    if vendor == "NVIDIA":
        candidate = "nvidia-cuda-legacy" if gpu.get("legacy") else "nvidia-cuda"
        return candidate if _supported(candidate, system) else CPU_BACKEND

    if vendor == "AMD":
        if system == "windows":
            # ROCm for Windows covers RDNA 3 and newer only, and it needs the
            # exact LLVM target. Without one, there is nothing to install.
            if gpu.get("gfx") and _supported("amd-rocm-windows", system):
                return "amd-rocm-windows"
            return CPU_BACKEND
        if system == "linux" and _supported("amd-rocm-linux", system):
            return "amd-rocm-linux"
        return CPU_BACKEND

    if vendor == "Intel" and _supported("intel-xpu", system):
        return "intel-xpu"

    if vendor == "Apple" and _supported("apple-mps", system):
        return "apple-mps"

    return CPU_BACKEND


def _supported(backend_id: str, system: str) -> bool:
    return system in (get(backend_id).get("pip") or {})


def pip_args(backend_id: str, gpu: dict | None = None) -> list[str]:
    """``pip install`` arguments for this backend on this OS.

    Empty list means the backend has no recipe for the current platform.
    """
    recipe = (get(backend_id).get("pip") or {}).get(os_key()) or []
    gfx = (gpu or {}).get("gfx") or ""
    return [str(arg).replace("{gfx}", gfx) for arg in recipe]


def comfy_args(backend_id: str) -> list[str]:
    return list(get(backend_id).get("comfy_args") or [])


def comfy_env(backend_id: str) -> dict[str, str]:
    env = get(backend_id).get("env") or {}
    return {str(k): str(v) for k, v in env.items()}


def portable_asset(backend_id: str) -> str | None:
    """Prebuilt Windows archive for this backend, if one exists."""
    return (get(backend_id).get("portable") or {}).get(os_key())


def portable_url(backend_id: str) -> str | None:
    asset = portable_asset(backend_id)
    if not asset:
        return None
    base = _data().get("portable_base_url") or ""
    return f"{base}{asset}" if base else None


def comfyui_repo() -> str:
    return _data().get("comfyui_repo") or "https://github.com/Comfy-Org/ComfyUI.git"


def label(backend_id: str) -> str:
    return get(backend_id).get("label") or backend_id


def notes_key(backend_id: str) -> str | None:
    return get(backend_id).get("notes_key")


def docs_url(backend_id: str) -> str | None:
    return get(backend_id).get("docs")


# ── Python version gate ──────────────────────────────────────────────────

def _fmt(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version)


def python_verdict(
    backend_id: str, version: tuple[int, int, int] | None = None
) -> tuple[str, str]:
    """Check an interpreter against the backend's supported range.

    Returns ``(state, required)`` where state is one of ``ok``, ``too_old``,
    ``too_new`` or ``blocked``, and ``required`` is a human range like
    ``3.10 - 3.14``.
    """
    version = version or sys.version_info[:3]
    spec = get(backend_id).get("python") or {}
    low = tuple(spec.get("min") or (3, 10))
    high = tuple(spec.get("max") or (3, 14))
    required = f"{_fmt(low)} - {_fmt(high)}"

    if _fmt(version) in {str(v) for v in (spec.get("blocked") or [])}:
        return "blocked", required
    if version[:2] < low[:2]:
        return "too_old", required
    if version[:2] > high[:2]:
        return "too_new", required
    return "ok", required


def preferred_python() -> str:
    """Interpreter version to create the engine environment with.

    3.13 is what upstream ships for every backend except AMD, and 3.12 is what
    AMD's own builds use. Both sit inside every supported range.
    """
    return "3.13"
