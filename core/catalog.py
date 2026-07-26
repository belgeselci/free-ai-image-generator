# -*- coding: utf-8 -*-
"""Reads ``models.json`` and works out what can actually be generated with.

A model is more than a filename. SDXL is one file; FLUX.2 is a diffusion model,
a text encoder and a VAE from three different folders. :class:`ModelChoice` is
the unit the rest of the app passes around, so a single-file and a multi-file
model look the same everywhere except inside the workflow builder.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from . import MODELS_PATH, backends, workflow

#: ComfyUI model folder -> (role in the graph, loader node, its input name).
#: The loader is how we ask the engine what is installed; the role is the key a
#: workflow builder looks the filename up under.
FOLDER_ROLES: dict[str, tuple[str, str, str]] = {
    "checkpoints": ("checkpoint", "CheckpointLoaderSimple", "ckpt_name"),
    "diffusion_models": ("unet", "UNETLoader", "unet_name"),
    "text_encoders": ("clip", "CLIPLoader", "clip_name"),
    "vae": ("vae", "VAELoader", "vae_name"),
}


@dataclass(frozen=True)
class ModelChoice:
    """Something the user can pick and generate with."""

    key: str                       # stable id, safe to persist in config
    label: str                     # shown in the dropdown
    architecture: str              # which workflow builder to use
    files: dict[str, str]          # role -> filename as the engine names it
    default_steps: int | None = None
    default_size: tuple[int, int] | None = None
    #: Guidance scale. Not cosmetic across variants: FLUX.2 klein wants 5 as a
    #: base model and 1 distilled, and the wrong one washes the image out.
    default_cfg: float | None = None
    from_catalog: bool = False

    @property
    def primary(self) -> str:
        """One filename to show or remember the choice by."""
        for role in ("checkpoint", "unet"):
            if role in self.files:
                return self.files[role]
        return next(iter(self.files.values()), "")


@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    try:
        loaded = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def installable() -> list[dict]:
    """Catalogue models with a workflow builder and no platform objection.

    A model is only offered for download when we can both fetch it and generate
    with it. Listing one we cannot run would fail after gigabytes of transfer.
    """
    supported = set(workflow.supported())
    system = backends.os_key()
    out = []
    for entry in _data().get("models") or []:
        if entry.get("graph") not in supported:
            continue
        if system in (entry.get("not_on") or []):
            continue
        out.append(entry)
    return out


def candidates() -> list[dict]:
    """Researched models that are not offered yet, with the reason."""
    return list(_data().get("candidates") or [])


def default() -> dict | None:
    models = installable()
    if not models:
        return None
    return next((m for m in models if m.get("recommended")), models[0])


def by_id(model_id: str) -> dict | None:
    return next((m for m in installable() if m.get("id") == model_id), None)


def download_mb(model: dict) -> int:
    listed = model.get("download_mb")
    if listed:
        return int(listed)
    return sum(int(entry.get("size_mb") or 0) for entry in model.get("files") or [])


def _entry_files(model: dict) -> dict[str, str]:
    """Map a catalogue entry's files to graph roles."""
    roles: dict[str, str] = {}
    for spec in model.get("files") or []:
        folder = str(spec.get("dest") or "checkpoints")
        role = FOLDER_ROLES.get(folder, (folder, "", ""))[0]
        name = spec.get("name") or str(spec.get("url", "")).rsplit("/", 1)[-1].split("?")[0]
        roles[role] = name
    return roles


def resolve_installed(client) -> list[ModelChoice]:
    """What is installed *and* runnable right now, newest concept first.

    Catalogue models come first, because they carry their architecture and their
    tuned defaults. Any remaining checkpoint sitting in ``models/checkpoints``
    is offered too — a user who dropped a community SDXL fine-tune in there
    should see it — as a plain ``checkpoint``.
    """
    choices: list[ModelChoice] = []
    claimed: set[str] = set()

    # Cache one lookup per loader rather than one per file.
    listings: dict[str, list[str]] = {}

    def listing(folder: str) -> list[str]:
        if folder not in listings:
            role_spec = FOLDER_ROLES.get(folder)
            if not role_spec or not role_spec[1]:
                listings[folder] = []
            else:
                listings[folder] = client.available_files(role_spec[1], role_spec[2])
        return listings[folder]

    for entry in installable():
        wanted = entry.get("files") or []
        present = True
        for spec in wanted:
            folder = str(spec.get("dest") or "checkpoints")
            name = spec.get("name") or str(spec.get("url", "")).rsplit("/", 1)[-1].split("?")[0]
            if name not in listing(folder):
                present = False
                break
        if not present:
            continue

        files = _entry_files(entry)
        size = entry.get("default_size")
        choices.append(
            ModelChoice(
                key=str(entry.get("id")),
                label=str(entry.get("label") or entry.get("id")),
                architecture=str(entry.get("graph") or "checkpoint"),
                files=files,
                default_steps=entry.get("default_steps"),
                default_size=(tuple(size) if isinstance(size, list) and len(size) == 2 else None),
                default_cfg=entry.get("default_cfg"),
                from_catalog=True,
            )
        )
        if "checkpoint" in files:
            claimed.add(files["checkpoint"])

    for name in listing("checkpoints"):
        if name in claimed:
            continue
        choices.append(
            ModelChoice(
                key=f"file:{name}",
                label=name,
                architecture="checkpoint",
                files={"checkpoint": name},
            )
        )

    return choices
