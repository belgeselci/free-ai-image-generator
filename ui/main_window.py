# -*- coding: utf-8 -*-
"""The application shell: header, sidebar, tab hosting and event plumbing.

Worker threads never touch widgets. They push onto :attr:`MainWindow.events`
and a Tk timer drains it, which keeps every widget call on the main thread.

Changing language or theme rebuilds the widget tree rather than trying to
retag every existing widget. It is a few milliseconds and it cannot leave a
half-translated or half-recoloured window behind.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import i18n
from core import APP_NAME, IMAGES_DIR, VERSION, backends, catalog, engine, gpu as gpu_mod
from core.comfy import ComfyClient
from core.config import Config
from core.jobs import JobRunner

from . import widgets
from .theme import GREEN, RED, Theme, apply_ttk
from .tab_generate import GenerateTab
from .tab_queue import QueueTab
from .tab_gallery import GalleryTab
from .tab_setup import SetupTab
from .tab_help import GuideTab, AboutTab

_STATUS_INTERVAL_MS = 8000


class MainWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.cfg = Config()

        # The product name appears inside translated prose, so it is registered
        # once here rather than passed at each call site.
        i18n.set_globals(app=APP_NAME)
        i18n.set_language(self.cfg["language"] or i18n.detect_language())
        self.theme = Theme(self.cfg["theme"])

        self.client = ComfyClient(port=int(self.cfg["engine_port"] or 8188))
        self.runner = JobRunner(self.client, IMAGES_DIR, self._from_worker)

        # Hardware facts, filled in by the startup probe.
        self.gpu: dict = {"vendor": "Unknown", "name": "", "gfx": None, "arch": None}
        self.backend_id: str = "cpu"
        self.install: engine.Install | None = None
        self.engine_process = None

        self.engine_alive = False
        #: Raw checkpoint filenames, as the Setup tab's probe reports them.
        self.checkpoints: list[str] = []
        #: What the Generate tab offers: catalogue models plus loose checkpoints.
        self.model_choices: list[catalog.ModelChoice] = []

        self.events: queue.Queue = queue.Queue()

        self.tabs = {
            "generate": GenerateTab(self),
            "queue": QueueTab(self),
            "gallery": GalleryTab(self),
            "setup": SetupTab(self),
            "guide": GuideTab(self),
            "about": AboutTab(self),
        }
        self.current = "generate"

        self._nav_buttons: dict[str, tk.Button] = {}
        self._tab_frames: dict[str, tk.Widget] = {}
        self._shell: tk.Frame | None = None

        self._configure_root()
        self._build()
        self._drain_events()
        self._schedule_status_check(initial=True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── translation shorthand ────────────────────────────────────────────

    @staticmethod
    def t(key: str, **fields) -> str:
        return i18n.t(key, **fields)

    # ── window scaffolding ───────────────────────────────────────────────

    def _configure_root(self) -> None:
        self.root.title(APP_NAME)
        self.root.geometry("1180x780")
        self.root.minsize(940, 620)
        self.root.configure(bg=self.theme["bg"])

    def _build(self) -> None:
        apply_ttk(self.root, self.theme)
        self.root.configure(bg=self.theme["bg"])

        self._shell = tk.Frame(self.root, bg=self.theme["bg"])
        self._shell.pack(fill="both", expand=True)

        self._build_header(self._shell)
        body = tk.Frame(self._shell, bg=self.theme["bg"])
        body.pack(fill="both", expand=True)

        self._build_sidebar(body)

        self._content = tk.Frame(body, bg=self.theme["surface"])
        self._content.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=(0, 14))

        self._tab_frames = {}
        self.show_tab(self.current, force=True)

    def rebuild(self) -> None:
        """Tear down and rebuild — used after a language or theme change."""
        if self._shell is not None:
            self._shell.destroy()
        self._build()
        self._paint_status()

    def _build_header(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=self.theme["header"], height=64)
        header.pack(fill="x")
        header.pack_propagate(False)

        left = tk.Frame(header, bg=self.theme["header"])
        left.pack(side="left", padx=18)
        widgets.label(
            left, self.theme, APP_NAME, surface="header", size=15, weight="bold"
        ).pack(anchor="w", pady=(12, 0))
        widgets.label(
            left, self.theme, self.t("app.tagline"), surface="header", muted=True, size=9
        ).pack(anchor="w")

        right = tk.Frame(header, bg=self.theme["header"])
        right.pack(side="right", padx=18)

        self._status_label = widgets.label(
            right, self.theme, self.t("status.checking"), surface="header", size=10
        )
        self._status_label.pack(side="right", padx=(14, 0))

        theme_button = widgets.button(
            right,
            self.theme,
            self.t("theme.dark") if self.theme.is_dark else self.t("theme.light"),
            self._toggle_theme,
        )
        theme_button.pack(side="right", padx=(10, 0))

        language = ttk.Combobox(
            right,
            values=list(i18n.available_languages().values()),
            state="readonly",
            style="Render.TCombobox",
            width=11,
        )
        language.set(i18n.available_languages().get(i18n.current_language(), "English"))
        language.bind("<<ComboboxSelected>>", self._on_language_selected)
        language.pack(side="right")

    def _build_sidebar(self, parent: tk.Frame) -> None:
        sidebar = tk.Frame(parent, bg=self.theme["bg"], width=190)
        sidebar.pack(side="left", fill="y", padx=(14, 14), pady=(14, 14))
        sidebar.pack_propagate(False)

        self._nav_buttons = {}
        for key in ("generate", "queue", "gallery", "setup", "guide", "about"):
            item = tk.Button(
                sidebar,
                text=self.t(f"nav.{key}"),
                command=lambda k=key: self.show_tab(k),
                relief="flat",
                bd=0,
                highlightthickness=0,
                cursor="hand2",
                anchor="w",
                padx=16,
                pady=11,
                bg=self.theme["bg"],
                fg=self.theme["muted"],
                activebackground=self.theme["hover"],
                activeforeground=self.theme["text"],
                font=self.theme.font(10),
            )
            item.pack(fill="x", pady=2)
            self._nav_buttons[key] = item

    def _paint_nav(self) -> None:
        for key, item in self._nav_buttons.items():
            active = key == self.current
            item.configure(
                bg=self.theme["surface_alt"] if active else self.theme["bg"],
                fg=self.theme["text"] if active else self.theme["muted"],
                font=self.theme.font(10, "bold" if active else "normal"),
            )

    # ── tabs ─────────────────────────────────────────────────────────────

    def show_tab(self, key: str, *, force: bool = False) -> None:
        if key not in self.tabs:
            return
        if key == self.current and not force and key in self._tab_frames:
            return

        for frame in self._tab_frames.values():
            frame.pack_forget()

        self.current = key
        frame = self._tab_frames.get(key)
        if frame is None:
            frame = self.tabs[key].build(self._content)
            self._tab_frames[key] = frame
        frame.pack(fill="both", expand=True)

        self._paint_nav()
        refresh = getattr(self.tabs[key], "on_show", None)
        if callable(refresh):
            refresh()

    # ── header actions ───────────────────────────────────────────────────

    def _on_language_selected(self, event: tk.Event) -> None:
        chosen = event.widget.get()
        for code, name in i18n.available_languages().items():
            if name == chosen:
                if code != i18n.current_language():
                    i18n.set_language(code)
                    self.cfg.set("language", code)
                    self.rebuild()
                return

    def _toggle_theme(self) -> None:
        name = self.theme.other()
        self.theme = Theme(name)
        self.cfg.set("theme", name)
        self.rebuild()

    # ── status ───────────────────────────────────────────────────────────

    def _paint_status(self) -> None:
        label = getattr(self, "_status_label", None)
        if label is None or not label.winfo_exists():
            return
        if self.engine_alive:
            label.configure(text="● " + self.t("status.connected"), fg=GREEN)
        else:
            label.configure(text="● " + self.t("status.disconnected"), fg=RED)

    def _schedule_status_check(self, *, initial: bool = False) -> None:
        threading.Thread(target=self._check_status, daemon=True).start()
        self.root.after(
            1200 if initial else _STATUS_INTERVAL_MS,
            self._schedule_status_check,
        )

    def _check_status(self) -> None:
        """Runs on a worker thread: no widget access here."""
        if not self.gpu.get("name"):
            detected = gpu_mod.detect()
            chosen = self.cfg["backend"] or backends.select(detected)
            if not backends.exists(chosen):
                chosen = backends.select(detected)
            self.events.put(("hardware", (detected, chosen)))

        install = engine.discover(self.cfg["engine_path"])
        alive = self.client.alive(timeout=2)
        names = self.client.checkpoints() if alive else []
        choices = catalog.resolve_installed(self.client) if alive else []
        self.events.put(("status", (alive, names, install, choices)))

    # ── worker → UI ──────────────────────────────────────────────────────

    def _from_worker(self, kind: str, payload: object) -> None:
        """Callback handed to background workers. Thread-safe by design."""
        self.events.put((kind, payload))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self._handle_event(kind, payload)
        except queue.Empty:
            pass
        self.root.after(120, self._drain_events)

    def _handle_event(self, kind: str, payload: object) -> None:
        if kind == "hardware":
            detected, backend_id = payload  # type: ignore[misc]
            self.gpu = detected
            self.backend_id = backend_id
            self._notify_tab("setup", "on_hardware")

        elif kind == "status":
            alive, names, install, choices = payload  # type: ignore[misc]
            changed = (
                alive != self.engine_alive
                or names != self.checkpoints
                or choices != self.model_choices
            )
            self.engine_alive = alive
            self.checkpoints = names
            self.model_choices = choices
            self.install = install
            self._paint_status()
            if changed:
                self._notify_tab("generate", "on_models_changed")
                self._notify_tab("setup", "on_status_changed")

        elif kind == "queue":
            self._notify_tab("queue", "on_queue_changed")

        elif kind == "image":
            self._notify_tab("gallery", "on_new_image", payload)

        elif kind == "finished":
            self._notify_tab("queue", "on_queue_changed")

        else:
            # Installer events (status/percent/log/done/failed/cancelled).
            self._notify_tab("setup", "on_install_event", kind, payload)

    def _notify_tab(self, tab_key: str, method: str, *args) -> None:
        """Call a tab hook, but only if that tab has actually been built."""
        if tab_key not in self._tab_frames:
            return
        handler = getattr(self.tabs.get(tab_key), method, None)
        if callable(handler):
            try:
                handler(*args)
            except tk.TclError:
                pass  # widget went away during a rebuild

    # ── helpers used by tabs ─────────────────────────────────────────────

    def warn(self, title_key: str, body_key: str, **fields) -> None:
        messagebox.showwarning(self.t(title_key), self.t(body_key, **fields))

    def inform(self, title_key: str, body_key: str, **fields) -> None:
        messagebox.showinfo(self.t(title_key), self.t(body_key, **fields))

    def error(self, title_key: str, body: str) -> None:
        messagebox.showerror(self.t(title_key), body)

    def ask(self, title: str, body: str) -> bool:
        return bool(messagebox.askyesno(title, body))

    def copy_to_clipboard(self, text: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def refresh_status_now(self) -> None:
        threading.Thread(target=self._check_status, daemon=True).start()

    # ── shutdown ─────────────────────────────────────────────────────────

    def _on_close(self) -> None:
        # An engine we started belongs to this session; one the user started
        # independently keeps running.
        if self.engine_process is not None:
            engine.stop(self.engine_process)
        self.root.destroy()


def run() -> None:
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()
