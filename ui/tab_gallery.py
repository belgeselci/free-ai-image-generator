# -*- coding: utf-8 -*-
"""The Gallery tab: thumbnails of everything generated so far.

Thumbnails use Tk's own PNG reader and integer subsampling, which keeps the
app dependency-free. Pillow would give nicer scaling but would also mean a
pip install before first run, and that trade is not worth it here.
"""
from __future__ import annotations

import os
import platform
import subprocess
import tkinter as tk
from pathlib import Path

from core import IMAGES_DIR

from . import widgets

_THUMB_TARGET = 240
_CELL_PADDING = 12
_MAX_THUMBS = 80
_FALLBACK_WIDTH = 900


class GalleryTab:
    def __init__(self, app) -> None:
        self.app = app
        self._grid: widgets.ScrollFrame | None = None
        self._count_label: tk.Label | None = None
        self._thumbs: list[tk.PhotoImage] = []
        self._paths: list[Path] = []
        self._columns = 1
        self._thumb_width = 0

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        frame = tk.Frame(parent, bg=theme["surface"])

        bar = tk.Frame(frame, bg=theme["surface"])
        bar.pack(fill="x", padx=24, pady=(20, 12))

        widgets.heading(bar, theme, t("nav.gallery")).pack(side="left")
        self._count_label = widgets.label(bar, theme, "", muted=True, size=9)
        self._count_label.pack(side="left", padx=(12, 0), pady=(4, 0))

        widgets.button(
            bar, theme, t("gallery.open_image_folder"), self._open_folder
        ).pack(side="right")
        widgets.button(bar, theme, t("gallery.refresh"), self.reload).pack(
            side="right", padx=(0, 8)
        )

        self._grid = widgets.ScrollFrame(frame, theme)
        self._grid.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self._grid.on_viewport_resize(self._on_resize)

        self.reload()
        return frame

    def _on_resize(self, width: int) -> None:
        """Re-flow only when the column count would actually change."""
        if not self._thumb_width:
            return
        if self._columns_for(width) != self._columns:
            self._render()

    # ── hooks ────────────────────────────────────────────────────────────

    def on_show(self) -> None:
        self.reload()

    def on_new_image(self, path: str) -> None:
        candidate = Path(path)
        if candidate not in self._paths:
            self._paths.insert(0, candidate)
        self._render()

    # ── data ─────────────────────────────────────────────────────────────

    def reload(self) -> None:
        try:
            found = [
                path
                for path in IMAGES_DIR.glob("*.png")
                if path.is_file()
            ]
            found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            found = []
        self._paths = found
        self._render()

    # ── rendering ────────────────────────────────────────────────────────

    def _render(self) -> None:
        if self._grid is None or not self._grid.winfo_exists():
            return
        app = self.app
        theme = app.theme

        for child in self._grid.inner.winfo_children():
            child.destroy()
        # Tk drops an image the moment nothing references it, so keep them.
        self._thumbs = []

        if self._count_label is not None and self._count_label.winfo_exists():
            self._count_label.configure(
                text=app.t("gallery.count", count=len(self._paths))
            )

        if not self._paths:
            widgets.label(
                self._grid.inner, theme, app.t("gallery.empty"), muted=True, size=11
            ).pack(pady=44)
            return

        # Build the thumbnails first. Integer subsampling means the result is
        # rarely exactly the target width, so the column count has to be based
        # on what we actually got — guessing from the target overflows the row.
        loaded: list[tuple[Path, tk.PhotoImage]] = []
        for path in self._paths[:_MAX_THUMBS]:
            try:
                image = tk.PhotoImage(file=str(path))
            except tk.TclError:
                continue  # not a PNG Tk can read, or a half-written file
            factor = max(1, image.width() // _THUMB_TARGET)
            thumb = image.subsample(factor, factor) if factor > 1 else image
            self._thumbs.append(thumb)
            loaded.append((path, thumb))

        if not loaded:
            return

        self._thumb_width = max(thumb.width() for _, thumb in loaded)
        self._columns = self._columns_for(self._grid.viewport_width)

        for index, (path, thumb) in enumerate(loaded):
            tk.Button(
                self._grid.inner,
                image=thumb,
                bg=theme["surface_alt"],
                activebackground=theme["surface_alt"],
                relief="flat",
                bd=0,
                highlightthickness=0,
                cursor="hand2",
                command=lambda p=path: self._open_full(p),
            ).grid(
                row=index // self._columns,
                column=index % self._columns,
                padx=6,
                pady=6,
            )

    def _columns_for(self, width: int) -> int:
        usable = width or _FALLBACK_WIDTH
        cell = (self._thumb_width or _THUMB_TARGET) + _CELL_PADDING
        return max(1, min(8, usable // cell))

    # ── actions ──────────────────────────────────────────────────────────

    def _open_full(self, path: Path) -> None:
        app = self.app
        theme = app.theme
        try:
            image = tk.PhotoImage(file=str(path))
        except tk.TclError:
            self._open_externally(path)
            return

        window = tk.Toplevel(app.root)
        window.title(path.name)
        window.configure(bg="#000000")
        # Held on the window itself so it lives exactly as long as the window.
        window._image_ref = image  # type: ignore[attr-defined]

        tk.Label(window, image=image, bg="#000000", bd=0).pack()
        tk.Label(
            window,
            text=str(path),
            bg="#000000",
            fg=theme["muted"],
            font=theme.font(9),
        ).pack(pady=6)
        window.bind("<Escape>", lambda _e: window.destroy())

    def _open_folder(self) -> None:
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        self._reveal(IMAGES_DIR)

    def _open_externally(self, path: Path) -> None:
        self._reveal(path)

    @staticmethod
    def _reveal(target: Path) -> None:
        system = platform.system()
        try:
            if system == "Windows":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif system == "Darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except (OSError, AttributeError):
            pass
