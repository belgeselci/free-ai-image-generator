# -*- coding: utf-8 -*-
"""Finding, launching and stopping a ComfyUI install.

Two layouts exist in the wild and both are supported:

* **portable** — what the official Windows archives unpack to: a
  ``python_embeded`` interpreter next to a ``ComfyUI`` source folder.
* **source** — a git clone with a ``venv`` or ``.venv`` beside ``main.py``.
"""
from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import ENGINE_DIR

_IS_WINDOWS = platform.system() == "Windows"
_EXE = ".exe" if _IS_WINDOWS else ""

_VENV_PYTHON = (
    ("venv", "Scripts", f"python{_EXE}"),
    ("venv", "bin", "python"),
    (".venv", "Scripts", f"python{_EXE}"),
    (".venv", "bin", "python"),
)


@dataclass(frozen=True)
class Install:
    """A usable ComfyUI installation."""

    main_py: Path
    python: Path | None
    kind: str  # "portable" | "source"

    @property
    def root(self) -> Path:
        """Directory containing ``main.py`` — ComfyUI's working directory."""
        return self.main_py.parent

    @property
    def models_dir(self) -> Path:
        return self.root / "models"

    @property
    def checkpoints_dir(self) -> Path:
        return self.models_dir / "checkpoints"

    @property
    def runnable(self) -> bool:
        return self.python is not None and self.python.exists()


def _find_python(comfy_dir: Path) -> tuple[Path | None, str]:
    for parts in _VENV_PYTHON:
        candidate = comfy_dir.joinpath(*parts)
        if candidate.is_file():
            return candidate, "source"

    # Portable layout keeps the interpreter beside the source folder, not in it.
    for base in (comfy_dir.parent, comfy_dir):
        candidate = base / "python_embeded" / f"python{_EXE}"
        if candidate.is_file():
            return candidate, "portable"

    return None, "source"


def inspect(path: str | Path | None) -> Install | None:
    """Identify an install at ``path``, looking one level down as well.

    Being forgiving here matters: users routinely pick the folder that
    *contains* the extracted archive rather than the archive's own folder.
    """
    if not path:
        return None
    root = Path(path).expanduser()
    if not root.is_dir():
        return None

    candidates = [root, root / "ComfyUI", root / "ComfyUI_windows_portable" / "ComfyUI"]
    # A single subdirectory is almost certainly the extracted archive.
    try:
        children = [child for child in root.iterdir() if child.is_dir()]
        if len(children) == 1:
            candidates += [children[0], children[0] / "ComfyUI"]
    except OSError:
        pass

    for candidate in candidates:
        main_py = candidate / "main.py"
        if main_py.is_file():
            python, kind = _find_python(candidate)
            return Install(main_py=main_py, python=python, kind=kind)
    return None


def discover(explicit: str | Path | None = None) -> Install | None:
    """Locate an install: the configured path first, then our own engine dir."""
    return inspect(explicit) or inspect(ENGINE_DIR)


def launch(
    install: Install,
    *,
    port: int,
    host: str = "127.0.0.1",
    extra_args: list[str] | None = None,
    env_overrides: dict[str, str] | None = None,
) -> subprocess.Popen:
    """Start the engine as a detached process and return the handle.

    No VRAM flags are passed. Current ComfyUI manages video memory
    dynamically, and hard-coding ``--lowvram`` now *disables* that and makes
    things worse on cards with memory to spare.
    """
    if not install.runnable:
        raise RuntimeError("no Python interpreter found for this install")

    args = [
        str(install.python),
        "-s",  # ignore user site-packages, as the official launchers do
        str(install.main_py),
        "--listen", host,
        "--port", str(port),
    ]
    args += extra_args or []

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(env_overrides or {})

    creation_flags = 0
    if _IS_WINDOWS:
        # Own console window: the engine's log is genuinely useful when a
        # model fails to load, and hiding it makes support impossible.
        creation_flags = subprocess.CREATE_NEW_CONSOLE

    return subprocess.Popen(
        args,
        cwd=str(install.root),
        env=env,
        creationflags=creation_flags,
    )


def stop(process: subprocess.Popen | None, timeout: float = 8.0) -> None:
    """Ask the engine to exit, then insist."""
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
    except OSError:
        pass
