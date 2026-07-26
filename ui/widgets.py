# -*- coding: utf-8 -*-
"""Small themed building blocks shared by the tabs."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .theme import Theme


class ScrollFrame(tk.Frame):
    """A vertically scrolling container. Add children to ``.inner``."""

    def __init__(self, parent: tk.Misc, theme: Theme, surface: str = "surface") -> None:
        background = theme[surface]
        super().__init__(parent, bg=background)
        self._theme = theme

        self._canvas = tk.Canvas(
            self, bg=background, highlightthickness=0, bd=0, takefocus=0
        )
        scrollbar = ttk.Scrollbar(
            self,
            orient="vertical",
            command=self._canvas.yview,
            style="Render.Vertical.TScrollbar",
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)

        self._canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.inner = tk.Frame(self._canvas, bg=background)
        self._window = self._canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._resize_callback: Callable[[int], None] | None = None

        self.inner.bind("<Configure>", self._on_inner_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)

        # Bind the wheel while the pointer is over this canvas only, so nested
        # or sibling scroll areas do not fight each other.
        self._canvas.bind("<Enter>", self._grab_wheel)
        self._canvas.bind("<Leave>", self._release_wheel)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self._canvas.itemconfigure(self._window, width=event.width)
        if self._resize_callback is not None:
            self._resize_callback(int(event.width))

    def on_viewport_resize(self, callback: Callable[[int], None]) -> None:
        """Be told the usable width whenever it changes."""
        self._resize_callback = callback

    @property
    def viewport_width(self) -> int:
        width = self._canvas.winfo_width()
        # Before the first layout pass Tk reports 1; give callers something sane.
        return width if width > 1 else 0

    def _grab_wheel(self, _event: tk.Event) -> None:
        self._canvas.bind_all("<MouseWheel>", self._on_wheel)
        self._canvas.bind_all("<Button-4>", self._on_wheel)  # X11
        self._canvas.bind_all("<Button-5>", self._on_wheel)

    def _release_wheel(self, _event: tk.Event) -> None:
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self._canvas.unbind_all(sequence)

    def _on_wheel(self, event: tk.Event) -> None:
        if getattr(event, "num", None) == 4:
            delta = -1
        elif getattr(event, "num", None) == 5:
            delta = 1
        else:
            # Windows reports multiples of 120; macOS reports small integers.
            delta = -1 if event.delta > 0 else 1
        self._canvas.yview_scroll(delta, "units")

    def scroll_to_top(self) -> None:
        self._canvas.yview_moveto(0.0)


def button(
    parent: tk.Misc,
    theme: Theme,
    text: str,
    command: Callable[[], None],
    *,
    kind: str = "ghost",
    enabled: bool = True,
) -> tk.Button:
    """A flat themed button. ``kind`` is ``primary``, ``ghost`` or ``danger``."""
    if kind == "primary":
        background, foreground = theme["primary"], theme["primary_text"]
        hover = theme["primary"]
    elif kind == "danger":
        background, foreground = theme["surface_alt"], "#EF4444"
        hover = theme["hover"]
    else:
        background, foreground = theme["surface_alt"], theme["text"]
        hover = theme["hover"]

    widget = tk.Button(
        parent,
        text=text,
        command=command,
        relief="flat",
        bd=0,
        highlightthickness=0,
        cursor="hand2" if enabled else "arrow",
        bg=background,
        fg=foreground,
        activebackground=hover,
        activeforeground=foreground,
        disabledforeground=theme["muted"],
        font=theme.font(10, "bold" if kind == "primary" else "normal"),
        padx=16,
        pady=8,
        state="normal" if enabled else "disabled",
    )

    if enabled and kind != "primary":
        widget.bind("<Enter>", lambda _e: widget.configure(bg=hover))
        widget.bind("<Leave>", lambda _e: widget.configure(bg=background))
    return widget


def card(parent: tk.Misc, theme: Theme) -> tk.Frame:
    return tk.Frame(parent, bg=theme["surface_alt"])


def heading(parent: tk.Misc, theme: Theme, text: str, *, surface: str = "surface") -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=theme[surface],
        fg=theme["text"],
        font=theme.font(12, "bold"),
        anchor="w",
        justify="left",
    )


def label(
    parent: tk.Misc,
    theme: Theme,
    text: str,
    *,
    surface: str = "surface",
    muted: bool = False,
    size: int = 10,
    weight: str = "normal",
    wrap: int = 0,
) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=theme[surface],
        fg=theme["muted"] if muted else theme["text"],
        font=theme.font(size, weight),
        anchor="w",
        justify="left",
        wraplength=wrap,
    )


def text_area(
    parent: tk.Misc, theme: Theme, height: int = 6
) -> tk.Text:
    widget = tk.Text(
        parent,
        height=height,
        bg=theme["surface_alt"],
        fg=theme["text"],
        insertbackground=theme["text"],
        selectbackground=theme["primary"],
        selectforeground=theme["primary_text"],
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=theme["border"],
        highlightcolor=theme["primary"],
        font=theme.font(10),
        wrap="word",
        padx=10,
        pady=8,
    )
    return widget


def entry(parent: tk.Misc, theme: Theme, textvariable: tk.StringVar | None = None) -> tk.Entry:
    return tk.Entry(
        parent,
        textvariable=textvariable,
        bg=theme["surface_alt"],
        fg=theme["text"],
        # Tk's default disabled colours are a light grey that looks like a hole
        # in a dark theme.
        disabledbackground=theme["surface"],
        disabledforeground=theme["muted"],
        insertbackground=theme["text"],
        selectbackground=theme["primary"],
        selectforeground=theme["primary_text"],
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=theme["border"],
        highlightcolor=theme["primary"],
        font=theme.font(10),
    )


def separator(parent: tk.Misc, theme: Theme) -> tk.Frame:
    return tk.Frame(parent, bg=theme["border"], height=1)


def checkbox(
    parent: tk.Misc,
    theme: Theme,
    text: str,
    variable: tk.Variable,
    command: Callable[[], None] | None = None,
    *,
    surface: str = "surface",
) -> tk.Checkbutton:
    return tk.Checkbutton(
        parent,
        text=text,
        variable=variable,
        command=command,
        bg=theme[surface],
        fg=theme["text"],
        activebackground=theme[surface],
        activeforeground=theme["text"],
        selectcolor=theme["surface_alt"],
        font=theme.font(10),
        relief="flat",
        bd=0,
        highlightthickness=0,
        anchor="w",
        cursor="hand2",
    )


def radio(
    parent: tk.Misc,
    theme: Theme,
    text: str,
    variable: tk.Variable,
    value: object,
    command: Callable[[], None] | None = None,
    *,
    surface: str = "surface",
) -> tk.Radiobutton:
    return tk.Radiobutton(
        parent,
        text=text,
        variable=variable,
        value=value,
        command=command,
        bg=theme[surface],
        fg=theme["text"],
        activebackground=theme[surface],
        activeforeground=theme["text"],
        selectcolor=theme["surface_alt"],
        font=theme.font(10),
        relief="flat",
        bd=0,
        highlightthickness=0,
        anchor="w",
        cursor="hand2",
    )
