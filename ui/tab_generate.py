# -*- coding: utf-8 -*-
"""The Generate tab: compose prompts and push them onto the queue."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk

from core import prompts, workflow

from . import widgets


class GenerateTab:
    def __init__(self, app) -> None:
        self.app = app
        self._prompts: tk.Text | None = None
        self._model: ttk.Combobox | None = None
        self._size = tk.StringVar()
        self._steps = tk.StringVar()
        self._negative = tk.StringVar()
        self._seed = tk.StringVar()
        self._count = tk.IntVar(value=1)
        self._linked = tk.BooleanVar(value=True)
        self._linked_row: tk.Widget | None = None
        self._by_label: dict[str, object] = {}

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
        widgets.heading(header, theme, t("gen.prompts_label")).pack(side="left")
        widgets.button(header, theme, t("gen.import_file"), self._import).pack(side="right")

        widgets.label(body, theme, t("gen.prompts_hint"), muted=True, size=9).pack(
            anchor="w", pady=(2, 8)
        )
        self._prompts = widgets.text_area(body, theme, height=8)
        self._prompts.pack(fill="x")
        self._import_note = widgets.label(body, theme, "", muted=True, size=9, wrap=800)
        self._import_note.pack(anchor="w", pady=(4, 0))

        widgets.label(body, theme, t("gen.negative_label"), weight="bold").pack(
            anchor="w", pady=(18, 0)
        )
        self._negative_hint = widgets.label(
            body, theme, t("gen.negative_hint"), muted=True, size=9, wrap=780
        )
        self._negative_hint.pack(anchor="w", pady=(2, 8))
        self._negative.set(app.cfg["negative"] or "")
        self._negative_entry = widgets.entry(body, theme, self._negative)
        self._negative_entry.pack(fill="x", ipady=6)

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

        seed_box = tk.Frame(row, bg=theme["surface"])
        seed_box.pack(side="left", padx=(0, 22))
        widgets.label(seed_box, theme, t("gen.seed_label"), weight="bold").pack(anchor="w")
        seed_entry = widgets.entry(seed_box, theme, self._seed)
        seed_entry.configure(width=13)
        seed_entry.pack(pady=(6, 0), ipady=4)

        model_box = tk.Frame(row, bg=theme["surface"])
        model_box.pack(side="left", fill="x", expand=True)
        widgets.label(model_box, theme, t("gen.model_label"), weight="bold").pack(anchor="w")
        self._model = ttk.Combobox(
            model_box, values=[], state="readonly", style="Render.TCombobox"
        )
        self._model.bind("<<ComboboxSelected>>", self._on_model_selected)
        self._model.pack(fill="x", pady=(6, 0))

        widgets.label(body, theme, t("gen.steps_hint"), muted=True, size=9).pack(
            anchor="w", pady=(8, 0)
        )
        widgets.label(body, theme, t("gen.seed_hint"), muted=True, size=9, wrap=800).pack(
            anchor="w", pady=(2, 0)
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
        choices = app.model_choices
        self._by_label = {choice.label: choice for choice in choices}

        if choices:
            self._model.configure(values=list(self._by_label), state="readonly")
            remembered = app.cfg["last_model"]
            match = next((c for c in choices if c.key == remembered), None)
            fresh = match is None
            if fresh:
                # Catalogue entries know their architecture and their tuned
                # defaults, so prefer one of those over a loose file.
                match = next((c for c in choices if c.from_catalog), choices[0])
            self._model.set(match.label)
            if fresh:
                # Landing on a model the user did not choose last time means the
                # remembered step count belongs to a different model, and across
                # architectures that number is not transferable.
                self._apply_model_defaults(match)
        else:
            placeholder = app.t(
                "gen.model_loading" if app.engine_alive else "gen.model_none"
            )
            self._model.configure(values=[placeholder], state="disabled")
            self._model.set(placeholder)

        self._sync_negative_state()

    def _selected_choice(self):
        if self._model is None or not self._model.winfo_exists():
            return None
        return getattr(self, "_by_label", {}).get(self._model.get())

    def _import(self) -> None:
        """Load prompts from a file, cleaning Midjourney parameters out of them."""
        app = self.app
        path = filedialog.askopenfilename(
            title=app.t("gen.import_file"),
            filetypes=[
                ("Prompt files", "*.txt *.json"),
                ("Text", "*.txt"),
                ("JSON", "*.json"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        try:
            result = prompts.import_file(path)
        except (OSError, ValueError) as exc:
            app.error("common.error", str(exc))
            return

        if not result.prompts:
            self._import_note.configure(text=app.t("gen.import_none"))
            return

        assert self._prompts is not None
        self._prompts.delete("1.0", "end")
        self._prompts.insert("1.0", "\n".join(result.prompts))

        lines = [app.t("gen.import_loaded", count=len(result.prompts))]
        if result.truncated:
            lines.append(app.t("gen.import_truncated", count=len(result.prompts)))

        if result.aspect and result.aspect_count:
            width, height = prompts.nearest_size(result.aspect, workflow.SIZE_PRESETS)
            for preset in workflow.SIZE_PRESETS:
                if preset[:2] == (width, height):
                    self._size.set(self._size_text(preset))
                    break
            lines.append(
                app.t(
                    "gen.import_aspect",
                    count=result.aspect_count,
                    ratio=f"{result.aspect[0]}:{result.aspect[1]}",
                    size=f"{width}×{height}",
                )
            )

        removed = result.dropped + result.images + result.unknown
        if removed:
            lines.append(app.t("gen.import_cleaned", count=removed))

        per_prompt = result.seeds + result.negatives
        if per_prompt:
            lines.append(app.t("gen.import_per_prompt", count=per_prompt))

        self._import_note.configure(text="  ".join(lines))

    def _sync_negative_state(self) -> None:
        """Say so when the chosen model ignores the negative prompt.

        FLUX.2 feeds an empty string to its negative encoder by design. Leaving
        the field live would invite the user to type something that is silently
        thrown away.
        """
        entry = getattr(self, "_negative_entry", None)
        hint = getattr(self, "_negative_hint", None)
        if entry is None or not entry.winfo_exists():
            return

        choice = self._selected_choice()
        used = choice is None or workflow.uses_negative(choice.architecture)
        entry.configure(state="normal" if used else "disabled")
        if hint is not None and hint.winfo_exists():
            hint.configure(
                text=self.app.t("gen.negative_hint" if used else "gen.negative_unused")
            )

    def _on_model_selected(self, _event=None) -> None:
        """Pull in the model's own defaults after the user switches model.

        Architectures differ by an order of magnitude here — SDXL wants ~24
        steps, FLUX.2 klein is a 4-step model — so keeping the previous number
        after a switch would quietly produce a slow or poor result.
        """
        self._sync_negative_state()
        self._apply_model_defaults(self._selected_choice())

    def _apply_model_defaults(self, choice) -> None:
        if choice is None:
            return
        if choice.default_steps:
            self._steps.set(str(choice.default_steps))
        if choice.default_size:
            for preset in workflow.SIZE_PRESETS:
                if preset[:2] == tuple(choice.default_size):
                    self._size.set(self._size_text(preset))
                    break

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

        choice = self._selected_choice()
        if choice is None:
            app.warn("gen.warn_no_model", "gen.warn_no_model_body")
            app.show_tab("setup")
            return

        width, height = self._selected_size()
        steps = self._selected_steps()
        negative = self._negative.get().strip()

        app.cfg.set("last_size", f"{width}x{height}", save=False)
        app.cfg.set("last_steps", steps, save=False)
        app.cfg.set("last_model", choice.key, save=False)
        app.cfg.set("negative", negative)

        app.runner.add(
            lines,
            negative=negative,
            width=width,
            height=height,
            steps=steps,
            model=choice.primary,
            files=dict(choice.files),
            architecture=choice.architecture,
            cfg=choice.default_cfg,
            seed=self._selected_seed(),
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

    def _selected_seed(self) -> int | None:
        """A fixed seed if the user typed a usable one, otherwise random."""
        raw = self._seed.get().strip()
        if not raw:
            return None
        try:
            value = int(raw)
        except ValueError:
            return None
        # ComfyUI takes a non-negative integer here.
        return value if value >= 0 else None

    def load_job(self, job) -> None:
        """Put a finished job's settings back into the form, ready to re-run.

        Called from the Queue tab. Fills in the seed that was actually used, so
        pressing add again reproduces the image rather than rolling a new one.
        """
        if self._prompts is None or not self._prompts.winfo_exists():
            return
        self._prompts.delete("1.0", "end")
        self._prompts.insert("1.0", job.prompt)
        self._steps.set(str(job.steps))
        self._negative.set(job.negative or "")
        self._count.set(2 if job.count == 2 else 1)
        self._linked.set(bool(job.linked))
        self._sync_linked_row()

        seed = job.seeds_used[0] if job.seeds_used else job.seed
        self._seed.set("" if seed is None else str(seed))

        for preset in workflow.SIZE_PRESETS:
            if preset[:2] == (job.width, job.height):
                self._size.set(self._size_text(preset))
                break

        if self._model is not None and self._model.winfo_exists():
            for label, choice in getattr(self, "_by_label", {}).items():
                if choice.primary == job.model:
                    self._model.set(label)
                    break
        self._sync_negative_state()

    def _selected_steps(self) -> int:
        try:
            return max(1, min(200, int(float(self._steps.get()))))
        except (TypeError, ValueError):
            return 24
