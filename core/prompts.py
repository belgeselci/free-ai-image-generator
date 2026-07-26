# -*- coding: utf-8 -*-
"""Midjourney prompt parsing, and the prompt bank.

People arrive with prompt collections written for Midjourney. Pasted straight
in, the ``--ar 16:9 --stylize 250`` tail is not read as instructions — it is
encoded as *text*, quietly polluting the conditioning. The result is a slightly
worse image and no error to explain it.

:func:`parse_midjourney` pulls those parameters out: the ones with an equivalent
here are returned as values, the rest are reported as dropped so the UI can say
what it changed rather than silently rewriting what the user typed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import BASE_DIR

#: Parameters we can honour, mapped to the field they fill.
#: Midjourney's own short and long forms both appear in the wild.
_ASPECT = ("ar", "aspect")
_NEGATIVE = ("no",)
_SEED = ("seed", "sameseed")

#: Parameters with no counterpart. Listed rather than matched by a catch-all so
#: an unfamiliar flag is reported as unknown instead of silently swallowed.
_KNOWN_DROPPED = {
    "v", "version", "niji", "style", "stylize", "s", "chaos", "c", "quality",
    "q", "weird", "w", "tile", "iw", "repeat", "r", "stop", "video", "upbeta",
    "creative", "test", "testp", "fast", "relax", "turbo", "raw", "cref",
    "sref", "oref", "cw", "sw", "ow", "p", "personalize", "draft", "exp",
}

_FLAG = re.compile(r"--([A-Za-z_]+)((?:\s+[^-\s][^\s]*)*)")
_IMAGE_URL = re.compile(r"https?://\S+\.(?:png|jpe?g|webp|gif)(?:\?\S*)?", re.I)
_WEIGHT = re.compile(r"::\s*(-?\d+(?:\.\d+)?)?")


@dataclass
class ParsedPrompt:
    """What a Midjourney prompt turns into here."""

    text: str
    negative: str = ""
    aspect: tuple[int, int] | None = None
    seed: int | None = None
    #: Parameters recognised as Midjourney's but with no equivalent.
    dropped: list[str] = field(default_factory=list)
    #: Parameters we did not recognise at all — worth showing separately, since
    #: they may be a typo in the prompt rather than a Midjourney feature.
    unknown: list[str] = field(default_factory=list)
    #: Image URLs used as image prompts, which this app cannot accept.
    images: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(
            self.negative or self.aspect or self.seed is not None
            or self.dropped or self.unknown or self.images
        )


def _split_values(raw: str) -> str:
    return " ".join(raw.split()).strip()


def _parse_aspect(value: str) -> tuple[int, int] | None:
    match = re.match(r"^\s*(\d{1,3})\s*[:x/]\s*(\d{1,3})\s*$", value)
    if not match:
        return None
    width, height = int(match.group(1)), int(match.group(2))
    return (width, height) if width and height else None


def _convert_weights(text: str) -> tuple[str, list[str]]:
    """Turn Midjourney's ``term::2`` into ComfyUI's ``(term:2)``.

    A negative weight has no equivalent in a positive prompt, so that term is
    handed back for the negative prompt instead — which is what it meant.
    """
    if "::" not in text:
        return text, []

    negatives: list[str] = []
    out: list[str] = []
    position = 0

    for match in _WEIGHT.finditer(text):
        chunk = text[position:match.start()]
        weight = match.group(1)
        position = match.end()

        # The weight applies to the phrase right before it, up to the previous
        # comma — not to everything since the last `::`.
        head, _, term = chunk.rpartition(",")
        term = term.strip()
        if head:
            out.append(head.rstrip(", ") + ", ")

        if not term:
            continue
        if weight is None:
            out.append(term + ", ")
        elif float(weight) < 0:
            negatives.append(term)
        elif float(weight) == 1:
            out.append(term + ", ")
        else:
            out.append(f"({term}:{float(weight):g}), ")

    out.append(text[position:])
    cleaned = "".join(out)
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    return cleaned.strip(" ,"), negatives


def parse_midjourney(raw: str) -> ParsedPrompt:
    """Split a Midjourney prompt into a usable prompt plus its parameters."""
    text = (raw or "").strip()

    images = _IMAGE_URL.findall(text)
    if images:
        text = _IMAGE_URL.sub("", text)

    negatives: list[str] = []
    aspect: tuple[int, int] | None = None
    seed: int | None = None
    dropped: list[str] = []
    unknown: list[str] = []

    def take(match: re.Match) -> str:
        nonlocal aspect, seed
        name = match.group(1).lower()
        value = _split_values(match.group(2) or "")

        if name in _ASPECT:
            parsed = _parse_aspect(value)
            if parsed:
                aspect = parsed
            else:
                unknown.append(f"--{name} {value}".strip())
        elif name in _NEGATIVE:
            if value:
                negatives.append(value)
        elif name in _SEED:
            if value.isdigit():
                seed = int(value)
            else:
                unknown.append(f"--{name} {value}".strip())
        elif name in _KNOWN_DROPPED:
            dropped.append(f"--{name}" + (f" {value}" if value else ""))
        else:
            unknown.append(f"--{name}" + (f" {value}" if value else ""))
        return " "

    text = _FLAG.sub(take, text)
    text, weight_negatives = _convert_weights(text)
    negatives.extend(weight_negatives)

    # Midjourney tolerates repeated commas and stray whitespace; the encoder
    # here does not care either, but a clean prompt is easier to edit.
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*,\s*", ", ", text).strip(" ,")

    return ParsedPrompt(
        text=text,
        negative=", ".join(part for part in negatives if part),
        aspect=aspect,
        seed=seed,
        dropped=dropped,
        unknown=unknown,
        images=images,
    )


def nearest_size(aspect: tuple[int, int], presets) -> tuple[int, int]:
    """Closest offered size to a requested aspect ratio."""
    wanted = aspect[0] / aspect[1]
    best = min(presets, key=lambda p: abs((p[0] / p[1]) - wanted))
    return best[0], best[1]


# ── importing a file of prompts ──────────────────────────────────────────

#: A prompt file is text the user chose, not input from the network, but there
#: is no reason to read an arbitrarily large one into memory.
MAX_IMPORT_BYTES = 32 * 1024 * 1024
MAX_IMPORT_PROMPTS = 5000


@dataclass
class ImportResult:
    """What came out of a prompt file, and what had to be changed."""

    prompts: list[str] = field(default_factory=list)
    #: Aspect ratio most prompts asked for, if they agreed on one.
    aspect: tuple[int, int] | None = None
    aspect_count: int = 0
    seeds: int = 0
    negatives: int = 0
    dropped: int = 0
    unknown: int = 0
    images: int = 0
    skipped: int = 0
    truncated: bool = False

    @property
    def touched(self) -> int:
        """How many Midjourney parameters were dealt with in total."""
        return self.aspect_count + self.seeds + self.negatives + self.dropped + self.images


def _read_lines(path: Path) -> list[str]:
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ValueError(f"file is larger than {MAX_IMPORT_BYTES // (1024 * 1024)} MB")

    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        items = data if isinstance(data, list) else (data.get("prompts") or [])
        out = []
        for item in items:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict) and item.get("text"):
                out.append(str(item["text"]))
        return out
    return text.splitlines()


def import_file(path: str | Path) -> ImportResult:
    """Read a prompt file, cleaning Midjourney parameters out of every line.

    One size and one seed apply to a whole queue here, while a Midjourney file
    can specify them per prompt. So those are counted and reported rather than
    applied line by line — except an aspect ratio the file broadly agrees on,
    which is worth offering as the size.
    """
    path = Path(path)
    result = ImportResult()

    lines = _read_lines(path)
    aspect_votes: dict[tuple[int, int], int] = {}

    for line in lines:
        stripped = line.strip()
        # Blank lines and `#` comments are how people annotate these files.
        if not stripped or stripped.startswith("#"):
            result.skipped += 1
            continue
        if len(result.prompts) >= MAX_IMPORT_PROMPTS:
            result.truncated = True
            break

        parsed = parse_midjourney(stripped)
        if not parsed.text:
            result.skipped += 1
            continue

        result.prompts.append(parsed.text)
        if parsed.aspect:
            aspect_votes[parsed.aspect] = aspect_votes.get(parsed.aspect, 0) + 1
        if parsed.seed is not None:
            result.seeds += 1
        if parsed.negative:
            result.negatives += 1
        result.dropped += len(parsed.dropped)
        result.unknown += len(parsed.unknown)
        result.images += len(parsed.images)

    if aspect_votes:
        result.aspect = max(aspect_votes, key=lambda key: aspect_votes[key])
        result.aspect_count = aspect_votes[result.aspect]

    return result


# ── prompt bank ──────────────────────────────────────────────────────────

#: Shipped with the app: a small set written for this project, MIT like the
#: rest of it.
BANK_PATH = BASE_DIR / "prompts.json"

#: Optional, never committed: drop your own collection here. Kept out of the
#: repository on purpose — a prompt collection usually belongs to whoever wrote
#: it, and this app is not the right thing to redistribute it with.
USER_BANK_PATHS = (
    BASE_DIR / "prompts.user.json",
    BASE_DIR / "prompts.user.txt",
)


@dataclass(frozen=True)
class BankEntry:
    text: str
    category: str = "other"
    source: str = "builtin"


def _load_json_bank(path: Path, source: str) -> list[BankEntry]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    entries: list[BankEntry] = []
    groups = data.get("categories") if isinstance(data, dict) else None
    if isinstance(groups, dict):
        for category, prompts in groups.items():
            for prompt in prompts or []:
                if isinstance(prompt, str) and prompt.strip():
                    entries.append(BankEntry(prompt.strip(), str(category), source))
        return entries

    # A plain list of strings, or of {"text": ..., "category": ...} objects.
    items = data if isinstance(data, list) else data.get("prompts", [])
    for item in items or []:
        if isinstance(item, str) and item.strip():
            entries.append(BankEntry(item.strip(), "other", source))
        elif isinstance(item, dict) and str(item.get("text", "")).strip():
            entries.append(
                BankEntry(
                    str(item["text"]).strip(),
                    str(item.get("category") or "other"),
                    source,
                )
            )
    return entries


def _load_text_bank(path: Path, source: str) -> list[BankEntry]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [
        BankEntry(line.strip(), "other", source)
        for line in lines
        if line.strip() and not line.lstrip().startswith("#")
    ]


def load_bank(include_user: bool = True) -> list[BankEntry]:
    """Built-in prompts, plus the user's own collection if they added one."""
    entries = _load_json_bank(BANK_PATH, "builtin")
    if not include_user:
        return entries

    for path in USER_BANK_PATHS:
        if not path.is_file():
            continue
        if path.suffix == ".json":
            entries += _load_json_bank(path, "user")
        else:
            entries += _load_text_bank(path, "user")
    return entries


def categories(entries: list[BankEntry]) -> list[str]:
    """Categories present, most populated first, so the filter is useful."""
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry.category] = counts.get(entry.category, 0) + 1
    return sorted(counts, key=lambda name: (-counts[name], name))


def search(entries: list[BankEntry], needle: str, category: str = "") -> list[BankEntry]:
    words = [word for word in (needle or "").lower().split() if word]
    out = []
    for entry in entries:
        if category and entry.category != category:
            continue
        haystack = entry.text.lower()
        if all(word in haystack for word in words):
            out.append(entry)
    return out
