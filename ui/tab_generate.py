# -*- coding: utf-8 -*-
"""The Generate tab: compose prompts and push them onto the queue."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core import workflow

from . import widgets


class GenerateTab:
    def __init__(self, app) -> None:
        self.app = app
        self._prompts: tk.Text | None = None
        self._model: ttk.Combobox | None = None
        self._size = tk.StringVar()
        self._steps = tk.StringVar()
        self._negative = tk.StringVar()
        self._count = tk.IntVar(value=1)
        self._linked = tk.BooleanVar(value=True)
        self._linked_row: tk.Widget | None = None

    # ── layout ───────────────────────────────────────────────────────────

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        scroll = widgets.ScrollFrame(parent, theme)
        body = tk.Frame(scroll.inner, bg=theme["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=20)

        widgets.heading(body, theme, t("gen.prompts_label")).pack(anchor="w")
        widgets.label(body, theme, t("gen.prompts_hint"), muted=True, size=9).pack(
            anchor="w", pady=(2, 8)
        )
        self._prompts = widgets.text_area(body, theme, height=8)
        self._prompts.pack(fill="x")

        widgets.label(body, theme, t("gen.negative_label"), weight="bold").pack(
            anchor="w", pady=(18, 0)
        )
        widgets.label(body, theme, t("gen.negative_hint"), muted=True, size=9).pack(
            anchor="w", pady=(2, 8)
        )
        self._negative.set(app.cfg["negative"] or "")
        widgets.entry(body, theme, self._negative).pack(fill="x", ipady=6)

        # Settings row -----------------------------------------------------
        row = tk.Frame(body, bg=theme["surface"])
        row.pack(fill="x", pady=(20, 0))

        size_box = tk.Frame(row, bg=theme["surface"])
        size_box.pack(side="left", padx=(0, 22))
        widgets.label(size_box, theme, t("gen.size_label"), weight="bold").pack(anchor="w")
        size_values = [self._size_text(preset) for preset in workflow.SIZE_PRESETS]
        size_combo = ttk.Combobox(
            size_box,
            values=size_values,
            state="readonly",
            style="Render.TCombobox",
            textvariable=self._size,
            width=22,
        )
        size_combo.pack(pady=(6, 0))
        stored = app.cfg["last_size"] or "1024x1024"
        self._size.set(
            next((value for value in size_values if value.startswith(stored.replace("x", "×"))),
                 size_values[0])
        )

        steps_box = tk.Frame(row, bg=theme["surface"])
        steps_box.pack(side="left", padx=(0, 22))
        widgets.label(steps_box, theme, t("gen.steps_label"), weight="bold").pack(anchor="w")
        self._steps.set(str(app.cfg["last_steps"] or 24))
        ttk.Spinbox(
            steps_box,
            from_=4,
            to=80,
            textvariable=self._steps,
            style="Render.TSpinbox",
            width=6,
        ).pack(pady=(6, 0))

        model_box = tk.Frame(row, bg=theme["surface"])
        model_box.pack(side="left", fill="x", expand=True)
        widgets.label(model_box, theme, t("gen.model_label"), weight="bold").pack(anchor="w")
        self._model = ttk.Combobox(
            model_box, values=[], state="readonly", style="Render.TCombobox"
        )
        self._model.pack(fill="x", pady=(6, 0))

        widgets.label(body, theme, t("gen.steps_hint"), muted=True, size=9).pack(
            anchor="w", pady=(8, 0)
        )

        # Count -----------------------------------------------------------
        widgets.separator(body, theme).pack(fill="x", pady=18)
        widgets.label(body, theme, t("gen.count_label"), weight="bold").pack(anchor="w")
        widgets.radio(
            body, theme, t("gen.count_single"), self._count, 1, self._sync_linked_row
        ).pack(anchor="w", pady=(6, 0))
        widgets.radio(
            body, theme, t("gen.count_double"), self._count, 2, self._sync_linked_row
        ).pack(anchor="w")

        self._linked_row = tk.Frame(body, bg=theme["surface"])
        widgets.checkbox(
            self._linked_row, theme, t("gen.linked_label"), self._linked
        ).pack(anchor="w")
        widgets.label(
            self._linked_row, theme, t("gen.linked_hint"), muted=True, size=9
        ).pack(anchor="w", padx=(24, 0))

        self._add_button = widgets.button(
            body, theme, t("gen.add_to_queue"), self._add, kind="primary"
        )
        self._add_button.pack(anchor="w", pady=(20, 4))

        self._sync_linked_row()
        self.on_models_changed()
        return scroll

    def _size_text(self, preset: tuple[int, int, str]) -> str:
        width, height, shape_key = preset
        return f"{width}×{height} · {self.app.t(shape_key)}"

    def _sync_linked_row(self) -> None:
        """The seed option only means something when generating a pair."""
        if self._linked_row is None:
            return
        if self._count.get() == 2:
            # Anchored to the button so the row always lands above it,
            # regardless of how many widgets precede it.
            self._linked_row.pack(anchor="w", pady=(10, 0), before=self._add_button)
        else:
            self._linked_row.pack_forget()

    # ── hooks ────────────────────────────────────────────────────────────

    def on_show(self) -> None:
        self.on_models_changed()

    def on_models_changed(self) -> None:
        if self._model is None or not self._model.winfo_exists():
            return
        app = self.app
        names = app.checkpoints
        if names:
            self._model.configure(values=names, state="readonly")
            remembered = app.cfg["last_model"]
            if remembered in names:
                self._model.set(remembered)
            else:
                # Prefer an SDXL-class checkpoint when several are installed.
                preferred = next(
                    (n for n in names if "xl" in n.lower() or "sd_xl" in n.lower()),
                    names[0],
                )
                self._model.set(preferred)
        else:
            placeholder = app.t(
                "gen.model_loading" if app.engine_alive else "gen.model_none"
            )
            self._model.configure(values=[placeholder], state="disabled")
            self._model.set(placeholder)

    # ── actions ──────────────────────────────────────────────────────────

    def _add(self) -> None:
        app = self.app
        assert self._prompts is not None

        lines = [
            line.strip()
            for line in self._prompts.get("1.0", "end").splitlines()
            if line.strip()
        ]
        if not lines:
            app.warn("common.warning", "gen.warn_no_prompt")
            return

        model = self._model.get() if self._model else ""
        if not app.checkpoints or model not in app.checkpoints:
            app.warn("gen.warn_no_model", "gen.warn_no_model_body")
            app.show_tab("setup")
            return

        width, height = self._selected_size()
        steps = self._selected_steps()
        negative = self._negative.get().strip()

        app.cfg.set("last_size", f"{width}x{height}", save=False)
        app.cfg.set("last_steps", steps, save=False)
        app.cfg.set("last_model", model, save=False)
        app.cfg.set("negative", negative)

        app.runner.add(
            lines,
            negative=negative,
            width=width,
            height=height,
            steps=steps,
            model=model,
            architecture="checkpoint",
            count=self._count.get(),
            linked=bool(self._linked.get()),
        )
        self._prompts.delete("1.0", "end")
        app.show_tab("queue")

    def _selected_size(self) -> tuple[int, int]:
        text = self._size.get()
        try:
            dimensions = text.split(" · ")[0]
            width, height = dimensions.split("×")
            return int(width), int(height)
        except (ValueError, IndexError):
            return 1024, 1024

    def _selected_steps(self) -> int:
        try:
            return max(1, min(200, int(float(self._steps.get()))))
        except (TypeError, ValueError):
            return 24
