# -*- coding: utf-8 -*-
"""The Queue tab: what is waiting, what is running, what failed and why."""
from __future__ import annotations

import tkinter as tk

from core import jobs as job_state

from . import widgets
from .theme import AMBER, GREEN, RED


class QueueTab:
    def __init__(self, app) -> None:
        self.app = app
        self._list: widgets.ScrollFrame | None = None
        self._start_button: tk.Button | None = None
        self._running_label: tk.Label | None = None
        self._tick_id: str | None = None

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        frame = tk.Frame(parent, bg=theme["surface"])

        bar = tk.Frame(frame, bg=theme["surface"])
        bar.pack(fill="x", padx=24, pady=(20, 12))

        widgets.heading(bar, theme, t("queue.title")).pack(side="left")

        widgets.button(bar, theme, t("queue.clear_all"), self._clear_all).pack(
            side="right"
        )
        widgets.button(bar, theme, t("queue.clear_done"), self._clear_done).pack(
            side="right", padx=(0, 8)
        )
        self._start_button = widgets.button(
            bar, theme, t("queue.start"), self._toggle, kind="primary"
        )
        self._start_button.pack(side="right", padx=(0, 8))

        self._list = widgets.ScrollFrame(frame, theme)
        self._list.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        self._render()
        return frame

    # ── hooks ────────────────────────────────────────────────────────────

    def on_show(self) -> None:
        self._render()

    def on_queue_changed(self) -> None:
        self._render()

    # ── actions ──────────────────────────────────────────────────────────

    def _toggle(self) -> None:
        app = self.app
        if app.runner.running:
            app.runner.request_stop()
            self._render()
            return

        if not app.engine_alive:
            app.warn("queue.err_engine_off", "queue.err_engine_off_body")
            app.show_tab("setup")
            return
        if not app.runner.pending_count():
            app.inform("queue.nothing_pending", "queue.nothing_pending_body")
            return
        app.runner.start()
        self._render()

    def _clear_done(self) -> None:
        self.app.runner.clear_finished()

    def _clear_all(self) -> None:
        self.app.runner.clear_all()

    # ── rendering ────────────────────────────────────────────────────────

    def _render(self) -> None:
        if self._list is None or not self._list.winfo_exists():
            return
        app = self.app
        theme = app.theme
        t = app.t

        for child in self._list.inner.winfo_children():
            child.destroy()
        self._running_label = None

        if self._start_button is not None and self._start_button.winfo_exists():
            if app.runner.stopping:
                text = t("queue.stopping")
            elif app.runner.running:
                text = t("queue.stop")
            else:
                text = t("queue.start")
            self._start_button.configure(text=text)

        if not app.runner.jobs:
            widgets.label(
                self._list.inner, theme, t("queue.empty"), muted=True, size=11
            ).pack(pady=44)
            return

        palette = {
            job_state.PENDING: (theme["muted"], t("queue.status_pending")),
            job_state.RUNNING: (theme["primary"], t("queue.status_running")),
            job_state.DONE: (GREEN, t("queue.status_done")),
            job_state.ERROR: (RED, t("queue.status_error")),
            job_state.CANCELLED: (AMBER, t("queue.status_cancelled")),
        }

        for job in app.runner.jobs:
            colour, status_text = palette.get(job.status, (theme["muted"], job.status))

            row = widgets.card(self._list.inner, theme)
            row.pack(fill="x", pady=4, padx=6)

            tk.Label(
                row,
                text="●",
                bg=theme["surface_alt"],
                fg=colour,
                font=theme.font(14),
            ).pack(side="left", padx=(12, 8))

            middle = tk.Frame(row, bg=theme["surface_alt"])
            middle.pack(side="left", fill="x", expand=True, pady=9)

            prompt = job.prompt if len(job.prompt) <= 96 else job.prompt[:95] + "…"
            widgets.label(
                middle, theme, prompt, surface="surface_alt", size=10
            ).pack(anchor="w")

            meta = t(
                "queue.meta_line",
                count=t("queue.meta_double" if job.count == 2 else "queue.meta_single"),
                seed=t(
                    "queue.meta_linked"
                    if (job.count == 2 and job.linked)
                    else "queue.meta_independent"
                ),
                width=job.width,
                height=job.height,
                steps=job.steps,
            )
            if job.error:
                meta = f"{meta} · {job.error}"
            widgets.label(
                middle, theme, meta, surface="surface_alt", muted=True, size=9,
                wrap=760,
            ).pack(anchor="w")

            # Removing a job that is mid-generation would leave the engine
            # working on something with nowhere to put the result.
            if job.status != job_state.RUNNING:
                tk.Button(
                    row,
                    text="✕",
                    command=lambda job_id=job.id: app.runner.remove(job_id),
                    relief="flat",
                    bd=0,
                    highlightthickness=0,
                    cursor="hand2",
                    bg=theme["surface_alt"],
                    fg=theme["muted"],
                    activebackground=theme["hover"],
                    activeforeground=RED,
                    font=theme.font(11),
                    padx=10,
                ).pack(side="right", padx=(0, 10))

            status_label = tk.Label(
                row,
                text=status_text,
                bg=theme["surface_alt"],
                fg=colour,
                font=theme.font(10, "bold"),
            )
            status_label.pack(side="right", padx=(14, 4))

            if job.status == job_state.RUNNING:
                # Held so the clock can update this one label rather than
                # rebuilding every row once a second.
                self._running_label = status_label

        self._schedule_tick()

    # ── elapsed clock ────────────────────────────────────────────────────

    def _schedule_tick(self) -> None:
        """Tick the running job's clock. Generation can take minutes, and a
        static "Generating…" gives no sign of whether anything is happening."""
        app = self.app
        if self._tick_id is not None:
            try:
                app.root.after_cancel(self._tick_id)
            except Exception:
                pass
            self._tick_id = None
        if any(job.status == job_state.RUNNING for job in app.runner.jobs):
            self._tick_id = app.root.after(1000, self._tick)

    def _tick(self) -> None:
        self._tick_id = None
        app = self.app
        label = self._running_label
        running = next(
            (job for job in app.runner.jobs if job.status == job_state.RUNNING), None
        )
        if running is None or label is None or not label.winfo_exists():
            return
        label.configure(
            text=f"{app.t('queue.status_running')}  "
            f"{app.t('queue.elapsed', seconds=int(running.elapsed))}"
        )
        self._schedule_tick()
