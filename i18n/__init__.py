# -*- coding: utf-8 -*-
"""Translation layer.

One flat JSON file per language, `<code>.json`, living next to this module.
Keys are dotted strings; values may contain `{placeholder}` fields.

Adding a language is a two-step job with no code changes:
  1. copy ``en.json`` to ``<code>.json`` and translate the values
  2. add ``<code>`` to :data:`LANGUAGES` below

A missing key falls back to English, then to the key itself, so a partial
translation degrades gracefully instead of crashing the UI.
"""
from __future__ import annotations

import json
import locale
import os
from pathlib import Path

I18N_DIR = Path(__file__).resolve().parent
FALLBACK = "en"

#: Language code -> name written in that language (never translated).
LANGUAGES = {
    "en": "English",
    "tr": "Türkçe",
    "es": "Español",
    "de": "Deutsch",
    "fr": "Français",
    "ru": "Русский",
}

# Windows' locale names are words, not codes ("Turkish_Türkiye"), so map the
# ones we ship. Keys are lowercase and matched against the first segment.
_WINDOWS_LOCALE_NAMES = {
    "english": "en",
    "turkish": "tr",
    "spanish": "es",
    "german": "de",
    "french": "fr",
    "russian": "ru",
}


def _locale_candidates() -> list[str]:
    """Locale strings to try, most explicit first."""
    out: list[str] = []

    forced = os.environ.get("RENDER_LANG", "").strip()
    if forced:
        out.append(forced)

    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var)
        if value:
            out.extend(value.split(":"))

    if os.name == "nt":
        # Ask Windows directly: this yields BCP-47 ("tr-TR"), which is cleaner
        # than the localised names Python's locale module reports here.
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            buf = ctypes.create_unicode_buffer(85)
            if kernel32.LCIDToLocaleName(kernel32.GetUserDefaultUILanguage(), buf, 85, 0):
                out.append(buf.value)
        except Exception:
            pass

    try:
        current = locale.getlocale()[0]
    except (TypeError, ValueError):
        current = None
    if current:
        out.append(current)

    return out


def detect_language() -> str:
    """Best guess at the user's language, falling back to English."""
    for candidate in _locale_candidates():
        head = candidate.strip().replace("-", "_").split("_")[0].lower()
        if not head:
            continue
        if head in LANGUAGES:
            return head
        mapped = _WINDOWS_LOCALE_NAMES.get(head)
        if mapped in LANGUAGES:
            return mapped
    return FALLBACK


def available_languages() -> dict[str, str]:
    """Declared languages whose JSON file is actually present."""
    return {c: n for c, n in LANGUAGES.items() if (I18N_DIR / f"{c}.json").is_file()}


class Translator:
    """Holds the active language and resolves keys against it."""

    def __init__(self, lang: str | None = None) -> None:
        self._loaded: dict[str, dict[str, str]] = {}
        self._globals: dict[str, object] = {}
        self.lang = FALLBACK
        self.set_language(lang or detect_language())

    def set_globals(self, **fields: object) -> None:
        """Fields available to every string without the caller passing them.

        Used for values that appear in prose but belong to the application, not
        to any one call site — the product name, above all. Without this, one
        forgotten keyword argument shows a literal ``{app}`` to the user.
        """
        self._globals.update(fields)

    def _strings(self, code: str) -> dict[str, str]:
        if code not in self._loaded:
            path = I18N_DIR / f"{code}.json"
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                # Reject a malformed file rather than letting str/dict confusion
                # surface later as a TypeError deep inside the UI.
                self._loaded[code] = {
                    k: v for k, v in data.items() if isinstance(v, str)
                }
            except Exception:
                self._loaded[code] = {}
        return self._loaded[code]

    def set_language(self, code: str) -> str:
        """Switch language. Unknown or unshipped codes fall back to English."""
        if code not in available_languages():
            code = FALLBACK
        self.lang = code
        self._strings(code)
        return code

    def t(self, key: str, **fields: object) -> str:
        """Translate ``key``, substituting ``{name}`` placeholders."""
        text = self._strings(self.lang).get(key)
        if text is None:
            text = self._strings(FALLBACK).get(key, key)
        merged = {**self._globals, **fields} if self._globals else fields
        if not merged:
            return text
        try:
            return text.format(**merged)
        except (KeyError, IndexError, ValueError):
            # A translator typo in a placeholder must not take the app down.
            return text


#: Process-wide translator. The UI reads this; tests may build their own.
translator = Translator()


def t(key: str, **fields: object) -> str:
    """Shorthand for ``translator.t``."""
    return translator.t(key, **fields)


def set_language(code: str) -> str:
    return translator.set_language(code)


def set_globals(**fields: object) -> None:
    translator.set_globals(**fields)


def current_language() -> str:
    return translator.lang
