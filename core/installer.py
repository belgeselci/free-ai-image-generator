# -*- coding: utf-8 -*-
"""The setup wizard: get an engine and a model onto this machine.

Two routes to an engine, picked by what the platform offers:

* **portable** (Windows) — download the official prebuilt archive for the
  detected backend and unpack it. Python and PyTorch are already inside, so
  there is no venv to create and no pip run to fail.
* **source** (everything else, or Windows with no matching archive) — clone
  ComfyUI, build a venv, install the backend's PyTorch, then its requirements.

Every long operation takes a :class:`threading.Event` and checks it between
chunks, so cancelling is immediate and leaves no half-written file behind.
"""
from __future__ import annotations

import os
import platform
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import APP_SLUG, ENGINE_DIR, SOURCE_URL, VERSION, backends, catalog, engine

_IS_WINDOWS = platform.system() == "Windows"
_NO_WINDOW = 0x08000000 if _IS_WINDOWS else 0
_USER_AGENT = f"{APP_SLUG}/{VERSION} (+{SOURCE_URL})"
_CHUNK = 1 << 20  # 1 MiB

Event = Callable[[str, object], None]


class Cancelled(Exception):
    """Raised inside a worker when the user asked to stop."""


class InstallError(RuntimeError):
    """A step failed for a reason worth showing the user verbatim."""


def fmt_bytes(count: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if count < 1024 or unit == "TB":
            return f"{count:.0f} {unit}" if unit in ("B", "KB") else f"{count:.1f} {unit}"
        count /= 1024
    return f"{count:.1f} TB"


# ── inspection ───────────────────────────────────────────────────────────

@dataclass
class Step:
    """One row in the Setup tab."""

    key: str                       # python | engine | torch | model
    state: str                     # ok | missing | unknown
    detail_key: str = ""
    detail_fields: dict = field(default_factory=dict)


def probe(
    *,
    config,
    gpu: dict,
    backend_id: str,
    client,
    install: engine.Install | None = None,
    choices=None,
) -> list[Step]:
    """Work out what is already in place. Cheap enough to call on a timer.

    ``choices`` lets a caller that has already resolved the installed models
    pass them in, rather than making the same loader queries a second time.
    """
    steps: list[Step] = []

    state, required = backends.python_verdict(backend_id)
    running = platform.python_version()
    steps.append(
        Step(
            key="python",
            state="ok" if state == "ok" else "missing",
            detail_key={
                "ok": "setup.python_ok",
                "too_old": "setup.python_too_old",
                "too_new": "setup.python_too_new",
                "blocked": "setup.python_blocked",
            }[state],
            detail_fields={"version": running, "required": required},
        )
    )

    alive = client.alive(timeout=2)
    install = install or engine.discover(config["engine_path"])
    port = config["engine_port"] or 8188

    if alive:
        engine_step = Step(
            key="engine",
            state="ok",
            detail_key="setup.engine_running",
            detail_fields={"port": port},
        )
    elif install and install.runnable:
        engine_step = Step(
            key="engine",
            state="ok",
            detail_key="setup.engine_found",
            detail_fields={"path": str(install.root)},
        )
    else:
        engine_step = Step(key="engine", state="missing", detail_key="setup.engine_missing")
    steps.append(engine_step)

    # PyTorch lives inside the engine environment. A running engine is proof it
    # imported, which is a stronger signal than anything we could check here.
    if alive:
        torch_step = Step(key="torch", state="ok", detail_key="setup.torch_ok")
    elif install and install.runnable:
        torch_step = Step(key="torch", state="ok", detail_key="setup.torch_unknown")
    else:
        torch_step = Step(key="torch", state="missing", detail_key="setup.torch_missing")
    steps.append(torch_step)

    # Ask what is *runnable*, not what is in models/checkpoints. A user who
    # installed only a multi-file model such as FLUX.2 has nothing in that
    # folder and would otherwise be told they have no model at all.
    if choices is None:
        choices = catalog.resolve_installed(client) if alive else []
    usable = [choice.label for choice in choices] if alive else []
    if usable:
        model_step = Step(
            key="model",
            state="ok",
            detail_key="setup.model_found",
            detail_fields={"names": ", ".join(usable[:4])},
        )
    elif alive:
        model_step = Step(key="model", state="missing", detail_key="setup.model_missing")
    elif install:
        # Engine present but stopped: look on disk instead of asking it.
        found = _local_weights(install)
        model_step = (
            Step(
                key="model",
                state="ok",
                detail_key="setup.model_found",
                detail_fields={"names": ", ".join(found[:4])},
            )
            if found
            else Step(key="model", state="missing", detail_key="setup.model_missing")
        )
    else:
        model_step = Step(key="model", state="unknown", detail_key="setup.model_unknown")
    steps.append(model_step)

    return steps


def _local_weights(install: engine.Install) -> list[str]:
    """Weight files on disk, across every folder a model can live in.

    Only used when the engine is stopped and cannot be asked. Deliberately does
    not try to work out which model each file belongs to — the point is just
    "is there anything here", so the tab does not claim an empty install.
    """
    found: list[str] = []
    for folder in catalog.FOLDER_ROLES:
        try:
            found += [
                path.name
                for path in (install.models_dir / folder).glob("*")
                if path.suffix in (".safetensors", ".ckpt", ".sft", ".gguf")
            ]
        except OSError:
            continue
    return sorted(found)


# ── downloading ──────────────────────────────────────────────────────────

def _ssl_context() -> ssl.SSLContext:
    # Certificate verification stays on. This downloads multi-gigabyte
    # executables and model weights; an unverified transport would make
    # tampering trivial and is never an acceptable shortcut here.
    return ssl.create_default_context()


def _download(
    url: str,
    target: Path,
    *,
    label: str,
    emit: Event,
    cancel: threading.Event,
) -> Path:
    """Fetch ``url`` to ``target``, resuming a previous attempt if possible."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    existing = partial.stat().st_size if partial.exists() else 0

    headers = {"User-Agent": _USER_AGENT}
    if existing:
        headers["Range"] = f"bytes={existing}-"

    request = urllib.request.Request(url, headers=headers)
    try:
        response = urllib.request.urlopen(
            request, timeout=60, context=_ssl_context()
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and existing:
            # Already complete from a previous run.
            os.replace(partial, target)
            return target
        if exc.code == 401:
            raise InstallError(
                f"{label}: the host requires an account for this file (HTTP 401)"
            ) from exc
        raise InstallError(f"{label}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise InstallError(f"{label}: {exc}") from exc

    with response:
        resumed = response.status == 206 and existing
        if not resumed:
            existing = 0
        declared = int(response.headers.get("Content-Length") or 0)
        total = declared + existing if declared else 0

        mode = "ab" if resumed else "wb"
        done = existing
        last_report = -1.0
        window_bytes = 0
        window_start = time.monotonic()
        rate = 0.0

        with open(partial, mode) as handle:
            while True:
                if cancel.is_set():
                    raise Cancelled
                chunk = response.read(_CHUNK)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                window_bytes += len(chunk)

                # Report every 2 MiB rather than every chunk: the UI queue does
                # not need a thousand updates for a 7 GB file.
                if done - last_report >= 2 * _CHUNK or last_report < 0:
                    last_report = done
                    elapsed = time.monotonic() - window_start
                    if elapsed >= 1.0:
                        rate = window_bytes / elapsed
                        window_bytes = 0
                        window_start = time.monotonic()
                    emit(
                        "status",
                        (
                            "setup.progress_download",
                            {
                                "what": label,
                                "percent": int(done * 100 / total) if total else 0,
                                "done": fmt_bytes(done),
                                "total": fmt_bytes(total) if total else "?",
                                # Shown because a host that throttles to a
                                # crawl is otherwise indistinguishable from a
                                # large file, and the fix - cancel and start
                                # again, which resumes - is not discoverable
                                # without it.
                                "rate": f"{fmt_bytes(rate)}/s" if rate else "…",
                            },
                        ),
                    )
                    emit("percent", (done / total) if total else None)

    if total and done < total:
        raise InstallError(f"{label}: transfer ended early ({fmt_bytes(done)} of {fmt_bytes(total)})")

    os.replace(partial, target)
    emit("percent", 1.0)
    return target


# ── extraction ───────────────────────────────────────────────────────────

def _seven_zip() -> str | None:
    for name in ("7z", "7za", "7zr"):
        found = shutil.which(name)
        if found:
            return found
    if _IS_WINDOWS:
        for candidate in (
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
        ):
            if Path(candidate).is_file():
                return candidate
    return None


def _extract_archive(archive: Path, destination: Path, *, emit: Event) -> None:
    """Unpack a ``.7z``.

    Windows ships bsdtar (libarchive) in ``System32`` from Windows 10 1803
    onward, and libarchive reads 7-Zip, so this needs no third-party tool on a
    default install. Real 7-Zip is preferred when present, and ``py7zr`` is
    accepted if the user happens to have it.
    """
    destination.mkdir(parents=True, exist_ok=True)

    seven = _seven_zip()
    if seven:
        command = [seven, "x", "-y", f"-o{destination}", str(archive)]
    elif shutil.which("tar"):
        command = ["tar", "-xf", str(archive), "-C", str(destination)]
    else:
        command = None

    if command:
        result = subprocess.run(
            command, capture_output=True, text=True, creationflags=_NO_WINDOW
        )
        if result.returncode == 0:
            return
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        detail = tail[-1] if tail else f"exit code {result.returncode}"
    else:
        detail = "no extractor available"

    try:
        import py7zr  # optional, not a dependency
    except ImportError:
        raise InstallError(f"could not extract {archive.name}: {detail}") from None

    with py7zr.SevenZipFile(archive, mode="r") as handle:
        handle.extractall(path=str(destination))


# ── interpreter discovery for the source route ───────────────────────────

def _interpreter_for_venv(backend_id: str) -> str:
    """An interpreter whose version this backend accepts."""
    import sys

    wanted = backends.preferred_python()
    candidates: list[list[str]] = []
    if _IS_WINDOWS:
        candidates.append(["py", f"-{wanted}"])
        candidates.append(["py", "-3.12"])
    candidates += [[f"python{wanted}"], ["python3.12"], ["python3"], ["python"]]

    for candidate in candidates:
        executable = candidate[0]
        if executable != "py" and not shutil.which(executable):
            continue
        try:
            probe_result = subprocess.run(
                candidate + ["-c", "import sys;print('%d.%d.%d' % sys.version_info[:3])"],
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        version = (probe_result.stdout or "").strip()
        if probe_result.returncode != 0 or not version:
            continue
        parts = tuple(int(piece) for piece in version.split(".") if piece.isdigit())
        if len(parts) == 3 and backends.python_verdict(backend_id, parts)[0] == "ok":
            return " ".join(candidate)

    # Fall back to ourselves if our own version is acceptable.
    if backends.python_verdict(backend_id)[0] == "ok":
        return sys.executable
    raise InstallError(
        "no suitable Python found; install "
        f"Python {backends.preferred_python()} and try again"
    )


# ── the wizard ───────────────────────────────────────────────────────────

class Installer:
    """Runs install work on a background thread."""

    def __init__(
        self,
        *,
        config,
        gpu: dict,
        backend_id: str,
        on_event: Event,
        engine_dir: Path | None = None,
    ) -> None:
        self.config = config
        self.gpu = gpu
        self.backend_id = backend_id
        self.on_event = on_event
        self.engine_dir = Path(engine_dir or ENGINE_DIR)
        self.cancel = threading.Event()
        self._thread: threading.Thread | None = None

    # -- lifecycle

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def request_cancel(self) -> None:
        self.cancel.set()

    def _emit(self, kind: str, payload: object = None) -> None:
        try:
            self.on_event(kind, payload)
        except Exception:
            pass

    def _spawn(self, work: Callable[[], None]) -> bool:
        if self.busy:
            return False
        self.cancel.clear()

        def runner() -> None:
            try:
                work()
                self._emit("done")
            except Cancelled:
                self._emit("cancelled")
            except InstallError as exc:
                self._emit("failed", str(exc))
            except Exception as exc:
                self._emit("failed", f"{type(exc).__name__}: {exc}")

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()
        return True

    # -- public entry points

    def install_engine(self) -> bool:
        return self._spawn(self._install_engine)

    def download_model(self, model: dict, install: engine.Install) -> bool:
        return self._spawn(lambda: self._download_model(model, install))

    # -- engine

    def _install_engine(self) -> None:
        asset_url = backends.portable_url(self.backend_id)
        if asset_url:
            self._install_portable(asset_url)
        else:
            self._install_from_source()

    def _install_portable(self, url: str) -> None:
        name = url.rsplit("/", 1)[-1]
        self.engine_dir.mkdir(parents=True, exist_ok=True)
        self._require_space(self.engine_dir, 12 * 1024**3)

        archive = self.engine_dir / name
        if not archive.is_file():
            _download(url, archive, label=name, emit=self._emit, cancel=self.cancel)
        self._check_cancelled()

        self._emit("status", ("setup.progress_extract", {"what": name}))
        self._emit("percent", None)
        _extract_archive(archive, self.engine_dir, emit=self._emit)
        self._check_cancelled()

        found = engine.inspect(self.engine_dir)
        if not found or not found.runnable:
            raise InstallError(
                "the archive unpacked but no runnable ComfyUI was found inside it"
            )

        # Keep the archive only if extraction failed; otherwise reclaim the space.
        try:
            archive.unlink()
        except OSError:
            pass

        self.config.set("engine_path", str(found.root))

    def _install_from_source(self) -> None:
        if not shutil.which("git"):
            raise InstallError("git is required for this platform and was not found")

        target = self.engine_dir / "ComfyUI"
        self._require_space(self.engine_dir, 10 * 1024**3)

        if not (target / "main.py").is_file():
            self._emit("status", ("setup.progress_download", {
                "what": "ComfyUI", "percent": 0, "done": "0 B", "total": "?",
            }))
            self._emit("percent", None)
            self._run(
                ["git", "clone", "--depth", "1", backends.comfyui_repo(), str(target)],
                "git clone",
            )
        self._check_cancelled()

        self._emit("status", ("setup.progress_venv", {}))
        interpreter = _interpreter_for_venv(self.backend_id).split()
        venv_dir = target / "venv"
        if not venv_dir.exists():
            self._run(interpreter + ["-m", "venv", str(venv_dir)], "venv")
        self._check_cancelled()

        found = engine.inspect(target)
        if not found or not found.runnable:
            raise InstallError("the virtual environment was created but has no interpreter")
        python = str(found.python)

        pip_args = backends.pip_args(self.backend_id, self.gpu)
        if not pip_args:
            raise InstallError(
                f"{backends.label(self.backend_id)} has no install recipe for this platform"
            )

        self._emit("status", ("setup.progress_torch", {
            "backend": backends.label(self.backend_id),
        }))
        self._emit("percent", None)
        self._run([python, "-m", "pip", "install", "--upgrade", "pip"], "pip upgrade",
                  allow_failure=True)
        self._run([python, "-m", "pip", "install"] + pip_args, "torch install")
        self._check_cancelled()

        self._emit("status", ("setup.progress_requirements", {}))
        self._run(
            [python, "-m", "pip", "install", "-r", str(target / "requirements.txt")],
            "requirements",
        )

        self.config.set("engine_path", str(found.root))

    # -- model

    def _download_model(self, model: dict, install: engine.Install) -> None:
        files = model.get("files") or []
        if not files:
            raise InstallError("this model entry lists no files")

        needed = sum(int(entry.get("size_mb") or 0) for entry in files) * 1024**2
        self._require_space(install.models_dir, int(needed * 1.1) or 1024**3)

        for entry in files:
            self._check_cancelled()
            url = entry["url"]
            name = entry.get("name") or url.rsplit("/", 1)[-1].split("?")[0]
            folder = install.models_dir / str(entry.get("dest") or "checkpoints")
            target = folder / name
            if target.is_file():
                continue
            _download(url, target, label=name, emit=self._emit, cancel=self.cancel)

    # -- helpers

    def _check_cancelled(self) -> None:
        if self.cancel.is_set():
            raise Cancelled

    def _require_space(self, where: Path, needed_bytes: int) -> None:
        probe_dir = where
        while not probe_dir.exists() and probe_dir != probe_dir.parent:
            probe_dir = probe_dir.parent
        try:
            free = shutil.disk_usage(probe_dir).free
        except OSError:
            return
        if free < needed_bytes:
            raise InstallError(
                f"not enough disk space: about {fmt_bytes(needed_bytes)} needed, "
                f"{fmt_bytes(free)} free"
            )

    def _run(self, command: list[str], label: str, *, allow_failure: bool = False) -> None:
        """Run a child process, streaming nothing but staying cancellable."""
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                creationflags=_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise InstallError(f"{label}: {exc}") from exc

        tail: list[str] = []
        assert process.stdout is not None
        for line in process.stdout:
            line = line.rstrip()
            if line:
                tail.append(line)
                del tail[:-40]  # keep the last 40 lines for the error message
                self._emit("log", line)
            if self.cancel.is_set():
                process.terminate()
                raise Cancelled

        code = process.wait()
        if code != 0 and not allow_failure:
            reason = tail[-1] if tail else f"exit code {code}"
            raise InstallError(f"{label}: {reason}")
