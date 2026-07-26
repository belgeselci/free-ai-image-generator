# -*- coding: utf-8 -*-
"""The Guide and About tabs — plain prose, no state."""
from __future__ import annotations

import tkinter as tk
import webbrowser

from core import APP_NAME, SOURCE_URL, VERSION, backends

from . import widgets

_GUIDE_SECTIONS = (
    "how_it_works",
    "first_run",
    "writing_prompts",
    "queue",
    "speed",
    "troubleshoot",
    "privacy",
)


class GuideTab:
    def __init__(self, app) -> None:
        self.app = app

    def build(self, parent: tk.Misc) -> tk.Widget:
        theme = self.app.theme
        t = self.app.t

        scroll = widgets.ScrollFrame(parent, theme)
        body = tk.Frame(scroll.inner, bg=theme["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=20)

        widgets.heading(body, theme, t("guide.title")).pack(anchor="w", pady=(0, 6))

        for section in _GUIDE_SECTIONS:
            block = tk.Frame(body, bg=theme["surface"])
            block.pack(fill="x", pady=(16, 0))
            widgets.label(
                block, theme, t(f"guide.{section}_h"), weight="bold", size=11
            ).pack(anchor="w")
            widgets.label(
                block,
                theme,
                # Passed to every section: str.format ignores fields a string
                # does not use, so only the ones that mention the app pick it up.
                t(f"guide.{section}_b", app=APP_NAME),
                muted=True,
                size=10,
                wrap=820,
            ).pack(anchor="w", pady=(4, 0))

        return scroll


class AboutTab:
    def __init__(self, app) -> None:
        self.app = app

    def build(self, parent: tk.Misc) -> tk.Widget:
        app = self.app
        theme = app.theme
        t = app.t

        scroll = widgets.ScrollFrame(parent, theme)
        body = tk.Frame(scroll.inner, bg=theme["surface"])
        body.pack(fill="both", expand=True, padx=24, pady=20)

        widgets.heading(body, theme, t("nav.about")).pack(anchor="w")
        widgets.label(
            body, theme, t("about.version", version=VERSION), muted=True, size=10
        ).pack(anchor="w", pady=(4, 18))

        for key in ("about.license", "about.engine_note", "about.translations"):
            widgets.label(body, theme, t(key), size=10, wrap=820).pack(
                anchor="w", pady=(0, 10)
            )

        widgets.separator(body, theme).pack(fill="x", pady=14)

        # A quick read on what the app decided about this machine — the first
        # thing worth knowing in a bug report.
        detected = app.gpu or {}
        summary = tk.Frame(body, bg=theme["surface"])
        summary.pack(fill="x")
        for caption, value in (
            (t("setup.gpu_vendor"), detected.get("name") or "—"),
            (t("setup.gpu_backend"), backends.label(app.backend_id)),
            (t("setup.gpu_arch"), detected.get("arch") or "—"),
        ):
            line = tk.Frame(summary, bg=theme["surface"])
            line.pack(fill="x", pady=2)
            widgets.label(line, theme, f"{caption}:", muted=True, size=9).pack(side="left")
            widgets.label(line, theme, str(value), size=9).pack(side="left", padx=(6, 0))

        buttons = tk.Frame(body, bg=theme["surface"])
        buttons.pack(anchor="w", pady=(20, 0))
        widgets.button(
            buttons,
            theme,
            t("about.source"),
            lambda: webbrowser.open(SOURCE_URL),
        ).pack(side="left")
        widgets.button(
            buttons,
            theme,
            t("about.report_issue"),
            lambda: webbrowser.open(f"{SOURCE_URL}/issues"),
        ).pack(side="left", padx=(8, 0))

        return scroll
