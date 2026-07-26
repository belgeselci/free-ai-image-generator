# -*- coding: utf-8 -*-
"""HTTP client for a locally running ComfyUI.

Current ComfyUI serves every route both bare (``/prompt``) and under an
``/api`` prefix. We probe once and prefer ``/api``, because that is the form
upstream documents going forward, while still working against older installs.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from . import DEFAULT_ENGINE_HOST, DEFAULT_ENGINE_PORT

_CHECKPOINT_NODE = "CheckpointLoaderSimple"


class ComfyError(RuntimeError):
    """The engine was reachable but refused or failed the request."""


class ComfyClient:
    def __init__(
        self,
        host: str = DEFAULT_ENGINE_HOST,
        port: int = DEFAULT_ENGINE_PORT,
    ) -> None:
        self.host = host
        self.port = port
        self._prefix: str | None = None

    # ── plumbing ─────────────────────────────────────────────────────────

    @property
    def base(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _url(self, path: str, prefix: str | None = None) -> str:
        active = self._prefix if prefix is None else prefix
        return f"{self.base}{active or ''}{path}"

    def _get(self, path: str, timeout: float = 10.0) -> bytes:
        with urllib.request.urlopen(self._url(path), timeout=timeout) as response:
            return response.read()

    def _post(self, path: str, payload: dict, timeout: float = 30.0) -> bytes:
        request = urllib.request.Request(
            self._url(path),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()

    def _probe_prefix(self, timeout: float = 3.0) -> str | None:
        """Find which route form this server answers on. None = unreachable."""
        for candidate in ("/api", ""):
            try:
                url = self._url("/system_stats", prefix=candidate)
                with urllib.request.urlopen(url, timeout=timeout):
                    self._prefix = candidate
                    return candidate
            except urllib.error.HTTPError:
                continue  # wrong prefix for this server, try the bare form
            except (urllib.error.URLError, OSError, TimeoutError):
                return None  # nothing listening at all
        return None

    # ── queries ──────────────────────────────────────────────────────────

    def alive(self, timeout: float = 3.0) -> bool:
        if self._prefix is not None:
            try:
                with urllib.request.urlopen(
                    self._url("/system_stats"), timeout=timeout
                ):
                    return True
            except urllib.error.HTTPError:
                self._prefix = None  # server changed under us; re-probe
            except (urllib.error.URLError, OSError, TimeoutError):
                return False
        return self._probe_prefix(timeout) is not None

    def available_files(self, node_class: str, input_name: str) -> list[str]:
        """Files a loader node offers — i.e. what is installed in its folder.

        Asking the loader is better than listing a directory: the engine already
        knows its own search paths, including any added through
        ``extra_model_paths.yaml``.
        """
        try:
            info = json.loads(self._get(f"/object_info/{node_class}", timeout=8))
            options = info[node_class]["input"]["required"][input_name][0]
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return []
        return [str(name) for name in options] if isinstance(options, list) else []

    def checkpoints(self) -> list[str]:
        """All-in-one checkpoints the engine can load."""
        return self.available_files(_CHECKPOINT_NODE, "ckpt_name")

    def system_stats(self) -> dict[str, Any]:
        try:
            return json.loads(self._get("/system_stats", timeout=8))
        except (OSError, ValueError):
            return {}

    # ── generation ───────────────────────────────────────────────────────

    def submit(self, graph: dict) -> str:
        """Queue a workflow and return its prompt id."""
        try:
            raw = self._post("/prompt", {"prompt": graph})
            response = json.loads(raw)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            raise ComfyError(detail or f"HTTP {exc.code}") from exc
        except (OSError, ValueError) as exc:
            raise ComfyError(str(exc)) from exc

        prompt_id = response.get("prompt_id")
        if not prompt_id:
            # Validation failures come back as a node_errors map, not an id.
            raise ComfyError(json.dumps(response.get("node_errors") or response)[:400])
        return str(prompt_id)

    def history(self, prompt_id: str) -> dict:
        try:
            return json.loads(self._get(f"/history/{prompt_id}", timeout=10))
        except (OSError, ValueError):
            return {}

    def outcome(self, prompt_id: str) -> tuple[str, dict | None]:
        """Poll one job. Returns ``(state, image)``.

        State is ``pending``, ``done``, ``error`` or ``unreachable``. ``image``
        is the first output image descriptor when done.

        ``unreachable`` matters: an engine that has died looks exactly like a
        slow one if the caller cannot tell the difference, and waiting out a
        full generation timeout on a closed socket wastes a quarter of an hour.
        """
        try:
            raw = self._get(f"/history/{prompt_id}", timeout=10)
        except urllib.error.HTTPError:
            # The server answered, it just did not like the request. Still alive.
            return "pending", None
        except (urllib.error.URLError, OSError, TimeoutError):
            return "unreachable", None

        try:
            entry = (json.loads(raw) or {}).get(prompt_id)
        except ValueError:
            return "pending", None
        if not entry:
            return "pending", None

        for node in (entry.get("outputs") or {}).values():
            images = node.get("images") or []
            if images:
                return "done", images[0]

        status = (entry.get("status") or {}).get("status_str")
        if status == "error":
            return "error", None
        # Present in history with no images and no error yet: still running.
        return "pending", None

    def image_bytes(
        self,
        filename: str,
        subfolder: str = "",
        kind: str = "output",
        timeout: float = 60.0,
    ) -> bytes:
        query = urllib.parse.urlencode(
            {"filename": filename, "subfolder": subfolder, "type": kind}
        )
        return self._get(f"/view?{query}", timeout=timeout)

    def interrupt(self) -> None:
        try:
            self._post("/interrupt", {}, timeout=5)
        except (OSError, ValueError):
            pass
