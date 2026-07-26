# -*- coding: utf-8 -*-
"""The Queue tab: what is waiting, what is running, what failed and why.

Rows are kept and updated in place rather than rebuilt. That is not premature
optimisation — rebuilding every row cost 1.9 s at 200 jobs, and the queue
redraws on every status change and every finished image, so a long queue spent
most of its time with a frozen window.
"""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass

from core import jobs as job_state

from . import widgets
from .theme import AMBER, GREEN, RED


@dataclass
class _Row:
    """The widgets belonging to one job."""

    frame: tk.Frame
    dot: tk.Label
    prompt: tk.Label
    meta: tk.Label
    status: tk.Label
    remove: tk.Button

    def destroy(self) -> None:
        self.frame.destroy()


class QueueTab:
    def __init__(self, app) -> None:
        self.app = app
        self._list: widgets.ScrollFrame | None = None
        self._start_button: tk.Button | None = None
        self._empty: tk.Label | None = None
        self._rows: dict[int, _Row] = {}
        self._tick_id: str | None = None
        self._refresh_pending = False

    # ── layout ───────────────────────────────────────────────────────────

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        frame = tk.Frame(parent, bg=theme["surface"])

        bar = tk.Frame(frame, bg=theme["surface"])
        bar.pack(fill="x", padx=24, pady=(20, 12))

        widgets.heading(bar, theme, t("queue.title")).pack(side="left")

        widgets.button(bar, theme, t("queue.clear_all"), self._clear_all).pack(side="right")
        widgets.button(bar, theme, t("queue.clear_done"), self._clear_done).pack(
            side="right", padx=(0, 8)
        )
        self._start_button = widgets.button(
            bar, theme, t("queue.start"), self._toggle, kind="primary"
        )
        self._start_button.pack(side="right", padx=(0, 8))

        self._list = widgets.ScrollFrame(frame, theme)
        self._list.pack(fill="both", expand=True, padx=18, pady=(0, 16))

        self._rows = {}
        self._empty = None
        self._sync()
        return frame

    # ── hooks ────────────────────────────────────────────────────────────

    def on_show(self) -> None:
        self._sync()

    def on_queue_changed(self) -> None:
        # Several events can land in one batch — a job finishing emits an image
        # and a status change together. Collapse them into one pass.
        if self._refresh_pending:
            return
        self._refresh_pending = True
        self.app.root.after_idle(self._sync)

    # ── actions ──────────────────────────────────────────────────────────

    def _toggle(self) -> None:
        app = self.app
        if app.runner.running:
            app.runner.request_stop()
            self._sync()
            return

        if not app.engine_alive:
            app.warn("queue.err_engine_off", "queue.err_engine_off_body")
            app.show_tab("setup")
            return
        if not app.runner.pending_count():
            app.inform("queue.nothing_pending", "queue.nothing_pending_body")
            return
        app.runner.start()
        self._sync()

    def _clear_done(self) -> None:
        self.app.runner.clear_finished()

    def _clear_all(self) -> None:
        self.app.runner.clear_all()

    # ── rendering ────────────────────────────────────────────────────────

    def _palette(self) -> dict[str, tuple[str, str]]:
        theme = self.app.theme
        t = self.app.t
        return {
            job_state.PENDING: (theme["muted"], t("queue.status_pending")),
            job_state.RUNNING: (theme["primary"], t("queue.status_running")),
            job_state.DONE: (GREEN, t("queue.status_done")),
            job_state.ERROR: (RED, t("queue.status_error")),
            job_state.CANCELLED: (AMBER, t("queue.status_cancelled")),
        }

    def _sync(self) -> None:
        """Bring the visible rows in line with the job list.

        Adds and removes only what changed, then updates text in place. Jobs are
        appended or dropped, never reordered, so packing new rows at the end
        keeps the display in the right order.
        """
        self._refresh_pending = False
        if self._list is None or not self._list.winfo_exists():
            return

        app = self.app
        theme = app.theme
        jobs = app.runner.jobs

        self._sync_start_button()

        if not jobs:
            for row in self._rows.values():
                row.destroy()
            self._rows.clear()
            if self._empty is None or not self._empty.winfo_exists():
                self._empty = widgets.label(
                    self._list.inner, theme, app.t("queue.empty"), muted=True, size=11
                )
                self._empty.pack(pady=44)
            return

        if self._empty is not None and self._empty.winfo_exists():
            self._empty.destroy()
            self._empty = None

        live = {job.id for job in jobs}
        for job_id in [job_id for job_id in self._rows if job_id not in live]:
            self._rows.pop(job_id).destroy()

        palette = self._palette()
        for job in jobs:
            row = self._rows.get(job.id)
            if row is None:
                row = self._build_row(job)
                self._rows[job.id] = row
            self._update_row(row, job, palette)

        self._schedule_tick()

    def _sync_start_button(self) -> None:
        button = self._start_button
        if button is None or not button.winfo_exists():
            return
        app = self.app
        if app.runner.stopping:
            text = app.t("queue.stopping")
        elif app.runner.running:
            text = app.t("queue.stop")
        else:
            text = app.t("queue.start")
        button.configure(text=text)

    def _build_row(self, job) -> _Row:
        theme = self.app.theme
        assert self._list is not None

        frame = widgets.card(self._list.inner, theme)
        frame.pack(fill="x", pady=4, padx=6)

        dot = tk.Label(frame, text="●", bg=theme["surface_alt"], font=theme.font(14))
        dot.pack(side="left", padx=(12, 8))

        middle = tk.Frame(frame, bg=theme["surface_alt"])
        middle.pack(side="left", fill="x", expand=True, pady=9)

        prompt = widgets.label(middle, theme, "", surface="surface_alt", size=10)
        prompt.pack(anchor="w")
        meta = widgets.label(
            middle, theme, "", surface="surface_alt", muted=True, size=9, wrap=760
        )
        meta.pack(anchor="w")

        remove = tk.Button(
            frame,
            text="✕",
            command=lambda job_id=job.id: self.app.runner.remove(job_id),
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
        )

        status = tk.Label(
            frame, text="", bg=theme["surface_alt"], font=theme.font(10, "bold")
        )
        status.pack(side="right", padx=(14, 4))

        return _Row(frame=frame, dot=dot, prompt=prompt, meta=meta, status=status,
                    remove=remove)

    def _update_row(self, row: _Row, job, palette) -> None:
        theme = self.app.theme
        t = self.app.t
        colour, status_text = palette.get(job.status, (theme["muted"], job.status))

        row.dot.configure(fg=colour)
        row.status.configure(text=status_text, fg=colour)

        prompt = job.prompt if len(job.prompt) <= 96 else job.prompt[:95] + "…"
        if row.prompt.cget("text") != prompt:
            row.prompt.configure(text=prompt)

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
        if row.meta.cget("text") != meta:
            row.meta.configure(text=meta)

        # Removing a job mid-generation would leave the engine working on
        # something with nowhere to put the result.
        removable = job.status != job_state.RUNNING
        shown = bool(row.remove.winfo_ismapped())
        if removable and not shown:
            row.remove.pack(side="right", padx=(0, 10))
        elif not removable and shown:
            row.remove.pack_forget()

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
        running = next(
            (job for job in app.runner.jobs if job.status == job_state.RUNNING), None
        )
        if running is None:
            return
        row = self._rows.get(running.id)
        if row is None or not row.status.winfo_exists():
            return
        row.status.configure(
            text=f"{app.t('queue.status_running')}  "
            f"{app.t('queue.elapsed', seconds=int(running.elapsed))}"
        )
        self._schedule_tick()
