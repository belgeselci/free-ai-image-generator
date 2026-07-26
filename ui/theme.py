# -*- coding: utf-8 -*-
"""Colour palettes and ttk styling.

Colours are passed around as a :class:`Theme` instance rather than module
globals, so switching theme is a matter of rebuilding the widget tree with a
different object — no stale globals, no half-recoloured window.
"""
from __future__ import annotations

from tkinter import ttk

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0F1117",
        "surface": "#171921",
        "surface_alt": "#1A1D26",
        "border": "#262A36",
        "text": "#E5E7EB",
        "muted": "#9CA3AF",
        "header": "#111318",
        "primary": "#5B7BF7",
        "primary_text": "#FFFFFF",
        "hover": "#222634",
    },
    "light": {
        "bg": "#F2F3F7",
        "surface": "#FFFFFF",
        "surface_alt": "#F0F2F7",
        "border": "#E5E7EB",
        "text": "#111827",
        "muted": "#6B7280",
        "header": "#FFFFFF",
        "primary": "#4F6EF7",
        "primary_text": "#FFFFFF",
        "hover": "#E8EBF5",
    },
}

# Semantic colours are shared: they must read the same in both themes.
GREEN = "#10B981"
RED = "#EF4444"
AMBER = "#F59E0B"

FONT = "Segoe UI"


class Theme:
    def __init__(self, name: str = "dark") -> None:
        self.name = name if name in PALETTES else "dark"
        self._colors = PALETTES[self.name]

    def __getitem__(self, key: str) -> str:
        return self._colors[key]

    @property
    def is_dark(self) -> bool:
        return self.name == "dark"

    def other(self) -> str:
        return "light" if self.is_dark else "dark"

    def font(self, size: int = 10, weight: str = "normal") -> tuple:
        return (FONT, size, weight)


def apply_ttk(root, theme: Theme) -> None:
    """Style the few ttk widgets we use — those with no tk equivalent."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")  # the only built-in theme that honours colours
    except Exception:
        pass

    style.configure(
        "Render.TCombobox",
        fieldbackground=theme["surface_alt"],
        background=theme["surface_alt"],
        foreground=theme["text"],
        arrowcolor=theme["muted"],
        bordercolor=theme["border"],
        lightcolor=theme["surface_alt"],
        darkcolor=theme["surface_alt"],
        selectbackground=theme["primary"],
        selectforeground=theme["primary_text"],
        padding=6,
    )
    style.map(
        "Render.TCombobox",
        fieldbackground=[("readonly", theme["surface_alt"])],
        foreground=[("readonly", theme["text"])],
    )

    style.configure(
        "Render.TSpinbox",
        fieldbackground=theme["surface_alt"],
        background=theme["surface_alt"],
        foreground=theme["text"],
        arrowcolor=theme["muted"],
        bordercolor=theme["border"],
        padding=5,
    )

    style.configure(
        "Render.Horizontal.TProgressbar",
        troughcolor=theme["surface_alt"],
        background=theme["primary"],
        bordercolor=theme["surface_alt"],
        lightcolor=theme["primary"],
        darkcolor=theme["primary"],
        thickness=6,
    )

    style.configure(
        "Render.Vertical.TScrollbar",
        troughcolor=theme["surface"],
        background=theme["border"],
        bordercolor=theme["surface"],
        arrowcolor=theme["muted"],
        darkcolor=theme["border"],
        lightcolor=theme["border"],
    )

    # The combobox popup is a Tk listbox, styled through the option database.
    root.option_add("*TCombobox*Listbox.background", theme["surface_alt"])
    root.option_add("*TCombobox*Listbox.foreground", theme["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", theme["primary"])
    root.option_add("*TCombobox*Listbox.selectForeground", theme["primary_text"])
