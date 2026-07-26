# -*- coding: utf-8 -*-
"""The Setup tab: detect the hardware, then install what is missing.

This is the tab that makes the app worth publishing — everything else assumes
an engine already exists. It shows four checks (Python, engine, PyTorch,
model), and each one either reports itself satisfied or offers the button that
fixes it.
"""
from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

import i18n
from core import APP_NAME, backends, catalog, engine
from core import installer as installer_mod

from . import widgets
from .theme import AMBER, GREEN, RED

_STEP_ORDER = ("python", "engine", "torch", "model")


class SetupTab:
    def __init__(self, app) -> None:
        self.app = app
        self.installer: installer_mod.Installer | None = None
        self._steps: list[installer_mod.Step] = []
        self._model_choice = tk.StringVar()

        self._hardware_box: tk.Frame | None = None
        self._steps_box: tk.Frame | None = None
        self._model_box: tk.Frame | None = None
        self._progress: ttk.Progressbar | None = None
        self._progress_indeterminate = False
        self._status_line: tk.Label | None = None
        self._log_line: tk.Label | None = None
        self._action_box: tk.Frame | None = None

    # ── layout ───────────────────────────────────────────────────────────

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        scroll = widgets.ScrollFrame(parent, theme)
        body = tk.Frame(scroll.inner, bg=theme["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=20)

        header = tk.Frame(body, bg=theme["surface"])
        header.pack(fill="x")
        widgets.heading(header, theme, t("setup.title")).pack(side="left")
        widgets.button(header, theme, t("setup.rescan"), self.rescan).pack(side="right")

        widgets.label(
            body, theme, t("setup.intro", app=APP_NAME), muted=True, size=10, wrap=820
        ).pack(anchor="w", pady=(6, 18))

        # Hardware --------------------------------------------------------
        widgets.label(body, theme, t("setup.hardware"), weight="bold", size=11).pack(
            anchor="w"
        )
        self._hardware_box = widgets.card(body, theme)
        self._hardware_box.pack(fill="x", pady=(8, 20))

        # Checks ----------------------------------------------------------
        self._steps_box = tk.Frame(body, bg=theme["surface"])
        self._steps_box.pack(fill="x")

        # Actions ---------------------------------------------------------
        self._action_box = tk.Frame(body, bg=theme["surface"])
        self._action_box.pack(fill="x", pady=(16, 0))

        # Progress --------------------------------------------------------
        progress_box = tk.Frame(body, bg=theme["surface"])
        progress_box.pack(fill="x", pady=(18, 0))
        self._progress = ttk.Progressbar(
            progress_box,
            style="Render.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
        )
        self._progress.pack(fill="x")
        self._status_line = widgets.label(progress_box, theme, "", muted=True, size=9,
                                          wrap=820)
        self._status_line.pack(anchor="w", pady=(6, 0))
        self._log_line = widgets.label(progress_box, theme, "", muted=True, size=8,
                                       wrap=820)
        self._log_line.pack(anchor="w")

        # Model -----------------------------------------------------------
        widgets.separator(body, theme).pack(fill="x", pady=20)
        widgets.label(
            body, theme, t("setup.model_picker_title"), weight="bold", size=11
        ).pack(anchor="w")
        self._model_box = tk.Frame(body, bg=theme["surface"])
        self._model_box.pack(fill="x", pady=(8, 0))

        self._render_hardware()
        self._render_models()
        self._render_actions()
        self.rescan()
        return scroll

    # ── hooks ────────────────────────────────────────────────────────────

    def on_show(self) -> None:
        self.rescan()

    def on_hardware(self) -> None:
        self._render_hardware()
        self._render_actions()
        self.rescan()

    def on_status_changed(self) -> None:
        # The installed markers come from the resolved model list, so they go
        # stale unless this redraws too.
        self._render_models()
        self.rescan()

    def on_install_event(self, kind: str, payload: object) -> None:
        """Events forwarded from the installer worker (and our own probe)."""
        if kind == "steps":
            self._steps = list(payload or [])  # type: ignore[arg-type]
            self._render_steps()
            self._render_actions()
            return

        if kind == "status":
            key, fields = payload  # type: ignore[misc]
            self._set_status(self.app.t(key, **(fields or {})))
        elif kind == "percent":
            self._set_percent(payload)  # type: ignore[arg-type]
        elif kind == "log":
            self._set_log(str(payload))
        elif kind == "done":
            self._set_percent(1.0)
            self._set_status(self.app.t("setup.done"))
            self._set_log("")
            self.app.refresh_status_now()
            self.rescan()
        elif kind == "cancelled":
            self._set_percent(0.0)
            self._set_status(self.app.t("setup.cancelled"))
            self.rescan()
        elif kind == "failed":
            self._set_percent(0.0)
            self._set_status(
                self.app.t("setup.failed", reason=str(payload))
                + "  "
                + self.app.t("setup.failed_hint")
            )
            self.rescan()

    # ── probing ──────────────────────────────────────────────────────────

    def rescan(self) -> None:
        self._set_status_if_idle(self.app.t("setup.progress_probe"))
        threading.Thread(target=self._probe_worker, daemon=True).start()

    def _probe_worker(self) -> None:
        app = self.app
        try:
            steps = installer_mod.probe(
                config=app.cfg,
                gpu=app.gpu,
                backend_id=app.backend_id,
                client=app.client,
                install=app.install,
                # Reuse what the status poll already resolved rather than making
                # the same four loader queries again.
                choices=app.model_choices,
            )
        except Exception:
            steps = []
        # Routed through the app queue so it lands on the Tk thread.
        app.events.put(("steps", steps))

    # ── rendering ────────────────────────────────────────────────────────

    def _render_hardware(self) -> None:
        box = self._hardware_box
        if box is None or not box.winfo_exists():
            return
        app = self.app
        theme = app.theme
        t = app.t

        for child in box.winfo_children():
            child.destroy()

        detected = app.gpu or {}
        name = detected.get("name") or t("setup.gpu_unknown")

        inner = tk.Frame(box, bg=theme["surface_alt"])
        inner.pack(fill="x", padx=14, pady=12)

        widgets.label(
            inner, theme, name, surface="surface_alt", weight="bold", size=11
        ).pack(anchor="w")

        facts = [
            f"{t('setup.gpu_vendor')}: {detected.get('vendor') or '—'}",
            f"{t('setup.gpu_backend')}: {backends.label(app.backend_id)}",
        ]
        if detected.get("arch"):
            facts.append(f"{t('setup.gpu_arch')}: {detected['arch']}")
        widgets.label(
            inner, theme, "  ·  ".join(facts), surface="surface_alt", muted=True, size=9
        ).pack(anchor="w", pady=(4, 0))

        notes_key = backends.notes_key(app.backend_id)
        if notes_key:
            widgets.label(
                inner, theme, t(notes_key), surface="surface_alt", muted=True, size=9,
                wrap=780,
            ).pack(anchor="w", pady=(6, 0))

        # Say so plainly when we had to fall back, rather than letting the user
        # wonder why a capable-looking card ended up on the CPU path.
        if app.backend_id == backends.CPU_BACKEND and detected.get("vendor") not in (
            None,
            "Unknown",
        ):
            widgets.label(
                inner,
                theme,
                t("setup.gpu_unsupported_note"),
                surface="surface_alt",
                size=9,
                wrap=780,
            ).pack(anchor="w", pady=(8, 0))

    def _render_steps(self) -> None:
        box = self._steps_box
        if box is None or not box.winfo_exists():
            return
        app = self.app
        theme = app.theme
        t = app.t

        for child in box.winfo_children():
            child.destroy()

        by_key = {step.key: step for step in self._steps}
        for key in _STEP_ORDER:
            step = by_key.get(key)
            if step is None:
                continue

            mark, colour = {
                "ok": ("✓", GREEN),
                "missing": ("✗", RED),
                "unknown": ("•", AMBER),
            }.get(step.state, ("•", AMBER))

            card = widgets.card(box, theme)
            card.pack(fill="x", pady=4)

            tk.Label(
                card,
                text=mark,
                bg=theme["surface_alt"],
                fg=colour,
                font=theme.font(14, "bold"),
            ).pack(side="left", padx=(14, 10))

            middle = tk.Frame(card, bg=theme["surface_alt"])
            middle.pack(side="left", fill="x", expand=True, pady=10)

            title = t(f"setup.step_{key}", backend=backends.label(app.backend_id))
            widgets.label(
                middle, theme, title, surface="surface_alt", weight="bold", size=10
            ).pack(anchor="w")
            widgets.label(
                middle,
                theme,
                t(step.detail_key, **step.detail_fields),
                surface="surface_alt",
                muted=True,
                size=9,
                wrap=640,
            ).pack(anchor="w")

            docs = backends.docs_url(app.backend_id)
            if key == "torch" and docs:
                widgets.button(
                    card, theme, t("setup.open_download_page"),
                    lambda url=docs: webbrowser.open(url),
                ).pack(side="right", padx=12)

    def _render_actions(self) -> None:
        box = self._action_box
        if box is None or not box.winfo_exists():
            return
        app = self.app
        theme = app.theme
        t = app.t

        for child in box.winfo_children():
            child.destroy()

        busy = self.installer is not None and self.installer.busy

        if busy:
            widgets.button(
                box, theme, t("common.cancel"), self._cancel, kind="danger"
            ).pack(side="left")
            return

        install = app.install
        if app.engine_alive:
            # An engine is answering. Where it came from does not matter — it may
            # be one we installed, one the user installed elsewhere, or one
            # running inside WSL2. Offering to install another would be wrong.
            widgets.button(
                box, theme, t("setup.stop_engine"), self._stop_engine
            ).pack(side="left")
        elif install is not None and install.runnable:
            widgets.button(
                box, theme, t("setup.start_engine"), self._start_engine, kind="primary"
            ).pack(side="left")
        else:
            widgets.button(
                box, theme, t("setup.install_engine"), self._install_engine,
                kind="primary",
            ).pack(side="left")

        widgets.button(box, theme, t("setup.pick_folder"), self._pick_folder).pack(
            side="left", padx=(8, 0)
        )

        manual = self._manual_command()
        if manual:
            widgets.button(
                box, theme, t("common.copy"), lambda: self._copy(manual)
            ).pack(side="right")

    def _render_models(self) -> None:
        box = self._model_box
        if box is None or not box.winfo_exists():
            return
        app = self.app
        theme = app.theme
        t = app.t

        for child in box.winfo_children():
            child.destroy()

        models = catalog.installable()
        if not models:
            widgets.label(box, theme, t("setup.model_missing"), muted=True, size=10).pack(
                anchor="w"
            )
            return

        if not self._model_choice.get():
            default = catalog.default()
            self._model_choice.set((default or models[0]).get("id", ""))

        # Choices resolve from what the engine can actually load, so their keys
        # tell us which catalogue entries are already on disk.
        installed = {choice.key for choice in app.model_choices}

        for model in models:
            card = widgets.card(box, theme)
            card.pack(fill="x", pady=4)

            inner = tk.Frame(card, bg=theme["surface_alt"])
            inner.pack(fill="x", padx=12, pady=10)

            title = model.get("label", model.get("id", "?"))
            if model.get("id") in installed:
                title = f"{title}  ·  {t('setup.model_installed')}"
            elif model.get("recommended"):
                title = f"{title}  ·  {t('setup.model_recommended')}"
            widgets.radio(
                inner,
                theme,
                title,
                self._model_choice,
                model.get("id", ""),
                surface="surface_alt",
            ).pack(anchor="w")

            size_mb = catalog.download_mb(model)
            facts = [
                f"{t('setup.model_license')}: {model.get('license', '—')}",
                f"{t('setup.model_size')}: {size_mb / 1024:.1f} GB",
                t(
                    "setup.model_commercial_ok"
                    if model.get("commercial")
                    else "setup.model_commercial_no"
                ),
            ]
            if model.get("vram_gb"):
                facts.append(t("setup.model_vram", gb=model["vram_gb"]))
            widgets.label(
                inner, theme, "  ·  ".join(facts), surface="surface_alt", muted=True,
                size=9, wrap=760,
            ).pack(anchor="w", padx=(24, 0))

            if model.get("notes"):
                widgets.label(
                    inner, theme, model["notes"], surface="surface_alt", muted=True,
                    size=8, wrap=760,
                ).pack(anchor="w", padx=(24, 0), pady=(2, 0))

        widgets.label(
            box, theme, t("setup.model_license_warning"), muted=True, size=9, wrap=800
        ).pack(anchor="w", pady=(10, 0))

        widgets.button(
            box, theme, t("setup.download_model"), self._download_model
        ).pack(anchor="w", pady=(12, 0))

    # ── progress helpers ─────────────────────────────────────────────────

    def _set_status(self, text: str) -> None:
        if self._status_line is not None and self._status_line.winfo_exists():
            self._status_line.configure(text=text)

    def _set_status_if_idle(self, text: str) -> None:
        busy = self.installer is not None and self.installer.busy
        if not busy:
            self._set_status(text)

    def _set_log(self, text: str) -> None:
        if self._log_line is not None and self._log_line.winfo_exists():
            self._log_line.configure(text=text[-160:])

    def _set_percent(self, fraction: float | None) -> None:
        bar = self._progress
        if bar is None or not bar.winfo_exists():
            return
        if fraction is None:
            # Work with no measurable total: keep the bar moving so the app
            # does not look hung during a git clone or a pip resolve.
            if not self._progress_indeterminate:
                bar.configure(mode="indeterminate")
                bar.start(18)
                self._progress_indeterminate = True
            return
        if self._progress_indeterminate:
            bar.stop()
            bar.configure(mode="determinate")
            self._progress_indeterminate = False
        bar.configure(value=max(0.0, min(1.0, fraction)) * 100)

    # ── actions ──────────────────────────────────────────────────────────

    def _ensure_installer(self) -> installer_mod.Installer:
        app = self.app
        if self.installer is None or not self.installer.busy:
            self.installer = installer_mod.Installer(
                config=app.cfg,
                gpu=app.gpu,
                backend_id=app.backend_id,
                on_event=app._from_worker,
            )
        return self.installer

    def _install_engine(self) -> None:
        app = self.app
        t = app.t

        portable = backends.portable_asset(app.backend_id)
        size_text = "~2-3 GB" if portable else "~4-6 GB"
        if not app.ask(
            t("setup.confirm_title"),
            t("setup.confirm_body", size=size_text),
        ):
            return

        worker = self._ensure_installer()
        if worker.install_engine():
            self._set_percent(None)
            self._set_status(t("setup.progress_probe"))
            self._render_actions()

    def _download_model(self) -> None:
        app = self.app
        t = app.t

        install = app.install or engine.discover(app.cfg["engine_path"])
        if install is None:
            app.warn("common.warning", "setup.engine_missing")
            return

        model = catalog.by_id(self._model_choice.get())
        if model is None:
            return

        size_gb = catalog.download_mb(model) / 1024
        if not app.ask(
            t("setup.confirm_title"),
            t("setup.confirm_body", size=f"{size_gb:.1f} GB"),
        ):
            return

        worker = self._ensure_installer()
        if worker.download_model(model, install):
            self._set_percent(0.0)
            self._set_status(t("setup.progress_model"))
            self._render_actions()

    def _cancel(self) -> None:
        if self.installer is not None:
            self.installer.request_cancel()
        self._set_status(self.app.t("queue.stopping"))

    def _start_engine(self) -> None:
        app = self.app
        install = app.install or engine.discover(app.cfg["engine_path"])
        if install is None or not install.runnable:
            app.warn("common.warning", "setup.engine_missing")
            return
        extra = list(backends.comfy_args(app.backend_id))
        configured = app.cfg["extra_engine_args"]
        if isinstance(configured, list):
            extra += [str(arg) for arg in configured]

        try:
            app.engine_process = engine.launch(
                install,
                port=int(app.cfg["engine_port"] or 8188),
                extra_args=extra,
                env_overrides=backends.comfy_env(app.backend_id),
            )
        except Exception as exc:
            app.error("common.error", str(exc))
            return
        self._set_status(app.t("setup.progress_starting"))
        app.root.after(4000, app.refresh_status_now)
        # ROCm takes over a minute to initialise on a cold start, so give it
        # room before concluding anything went wrong.
        app.root.after(90_000, lambda: self._report_start_failure(install))

    def _report_start_failure(self, install) -> None:
        """If the engine never came up, show why instead of staying silent."""
        app = self.app
        if app.engine_alive:
            return
        tail = engine.log_tail(install, lines=6)
        if tail:
            self._set_status(app.t("setup.failed", reason=tail.splitlines()[-1]))
            self._set_log(tail.replace("\n", "  ·  "))

    def _stop_engine(self) -> None:
        app = self.app
        if app.engine_process is None:
            # Started outside this app; we have no handle and must not guess
            # which process to kill.
            app.inform("common.info", "setup.engine_running", port=app.cfg["engine_port"])
            return
        engine.stop(app.engine_process)
        app.engine_process = None
        app.refresh_status_now()

    def _pick_folder(self) -> None:
        app = self.app
        chosen = filedialog.askdirectory(title=app.t("setup.pick_folder"))
        if not chosen:
            return
        found = engine.inspect(chosen)
        if found is None:
            app.error("common.error", app.t("setup.engine_missing"))
            return
        app.cfg.set("engine_path", str(found.root))
        app.install = found
        app.refresh_status_now()
        self.rescan()
        self._render_actions()

    def _manual_command(self) -> str:
        """What the user would type to do this by hand."""
        app = self.app
        url = backends.portable_url(app.backend_id)
        if url:
            return url
        args = backends.pip_args(app.backend_id, app.gpu)
        return "pip install " + " ".join(args) if args else ""

    def _copy(self, text: str) -> None:
        self.app.copy_to_clipboard(text)
        self._set_status(self.app.t("common.copied") + ": " + text)
