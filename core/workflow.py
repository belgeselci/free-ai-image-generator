# -*- coding: utf-8 -*-
"""ComfyUI workflow graphs, one builder per model architecture.

Adding an architecture means writing a builder and registering it here, then
pointing a ``models.json`` entry at it with ``"graph": "<name>"``. Nothing
else in the app needs to know the difference.

Only architectures with a builder are offered for install — see the
``candidates`` list in ``models.json`` for what is researched but not wired up.
"""
from __future__ import annotations

from typing import Callable

from . import NEGATIVE_DEFAULT


def _checkpoint(
    *,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
    model: str,
    cfg: float = 7.0,
    sampler: str = "dpmpp_2m",
    scheduler: str = "karras",
) -> dict:
    """All-in-one checkpoint: SD 1.5 / SD 2.x / SDXL and their fine-tunes.

    One file supplies the model, the text encoder and the VAE, which is why
    this is the simplest graph — and why it covers the largest number of
    community models.
    """
    return {
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": model},
        },
        "5": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["4", 1]},
        },
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative or NEGATIVE_DEFAULT, "clip": ["4", 1]},
        },
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"images": ["8", 0], "filename_prefix": "render"},
        },
    }


BUILDERS: dict[str, Callable[..., dict]] = {
    "checkpoint": _checkpoint,
}


def supported() -> tuple[str, ...]:
    return tuple(BUILDERS)


def build(architecture: str = "checkpoint", **fields) -> dict:
    """Build a graph for ``architecture``.

    Raises :class:`KeyError` for an unknown architecture — that means a
    ``models.json`` entry points at a builder nobody wrote yet, and failing
    loudly beats silently generating with the wrong graph.
    """
    try:
        builder = BUILDERS[architecture]
    except KeyError:
        raise KeyError(
            f"no workflow builder for architecture {architecture!r}; "
            f"available: {', '.join(sorted(BUILDERS))}"
        ) from None
    return builder(**fields)


#: Size presets offered in the UI, with an i18n key for the shape descriptor.
#: These are the aspect ratios SDXL was trained on — straying far from them
#: produces duplicated subjects and stretched anatomy.
SIZE_PRESETS: tuple[tuple[int, int, str], ...] = (
    (1024, 1024, "size.square"),
    (1152, 896, "size.landscape"),
    (896, 1152, "size.portrait"),
    (1216, 832, "size.landscape"),
    (832, 1216, "size.portrait"),
    (1344, 768, "size.wide"),
    (768, 1344, "size.portrait"),
    (768, 768, "size.square"),
)
