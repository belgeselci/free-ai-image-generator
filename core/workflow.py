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
    files: dict[str, str],
    cfg: float = 7.0,
    sampler: str = "dpmpp_2m",
    scheduler: str = "karras",
    **_ignored,
) -> dict:
    """All-in-one checkpoint: SD 1.5 / SD 2.x / SDXL and their fine-tunes.

    One file supplies the model, the text encoder and the VAE, which is why
    this is the simplest graph — and why it covers the largest number of
    community models.
    """
    return {
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": files["checkpoint"]},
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


def _flux2(
    *,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
    files: dict[str, str],
    cfg: float = 5.0,
    sampler: str = "euler",
    **_ignored,
) -> dict:
    """FLUX.2 [klein], 4B and 9B.

    Three files from three folders, and a sampler chain rather than a single
    KSampler. Topology and every input name come from the template ComfyUI
    ships (``image_flux2_klein_text_to_image.json``), checked against a running
    engine — see ``docs/model-architectures.md``.

    The negative prompt is deliberately dropped: upstream's own template feeds
    an empty string to the negative encoder, and FLUX.2 is not trained to use
    one the way SD models are. Passing the user's text here would diverge from
    the reference workflow rather than improve on it.
    """
    return {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": files["unet"], "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": files["clip"], "type": "flux2"},
        },
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}},
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["2", 0]},
        },
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {
            "class_type": "CFGGuider",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "cfg": cfg,
            },
        },
        "7": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": sampler}},
        "8": {
            "class_type": "Flux2Scheduler",
            "inputs": {"steps": steps, "width": width, "height": height},
        },
        "9": {
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "10": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["10", 0],
                "guider": ["6", 0],
                "sampler": ["7", 0],
                "sigmas": ["8", 0],
                "latent_image": ["9", 0],
            },
        },
        "12": {
            # SamplerCustomAdvanced returns two latents; [0] is the one to decode.
            "class_type": "VAEDecode",
            "inputs": {"samples": ["11", 0], "vae": ["3", 0]},
        },
        "13": {
            "class_type": "SaveImage",
            "inputs": {"images": ["12", 0], "filename_prefix": "render"},
        },
    }


def _z_image(
    *,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
    files: dict[str, str],
    cfg: float = 1.0,
    sampler: str = "res_multistep",
    scheduler: str = "simple",
    shift: float = 3.0,
    **_ignored,
) -> dict:
    """Z-Image Turbo.

    Three files again, but a different shape from FLUX.2: a plain ``KSampler``
    rather than a sampler chain, an AuraFlow sampling patch on the model, and an
    SD3-style latent. Topology from ``image_z_image_turbo.json``.

    Two details worth not "fixing":

    * the text encoder loads as ``lumina2``, not ``flux2``, even though it is
      the same Qwen3 family of files;
    * the negative conditioning is the *positive* conditioning run through
      ``ConditioningZeroOut``, not an empty text encode. At cfg 1 the negative
      branch is unused anyway, but zeroing keeps the tensor shapes matched.
    """
    return {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": files["unet"], "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": files["clip"], "type": "lumina2"},
        },
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}},
        "4": {
            "class_type": "ModelSamplingAuraFlow",
            "inputs": {"model": ["1", 0], "shift": shift},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["2", 0]},
        },
        "6": {
            "class_type": "ConditioningZeroOut",
            "inputs": {"conditioning": ["5", 0]},
        },
        "7": {
            "class_type": "EmptySD3LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["4", 0],
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "positive": ["5", 0],
                "negative": ["6", 0],
                "latent_image": ["7", 0],
                "denoise": 1.0,
            },
        },
        "9": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["8", 0], "vae": ["3", 0]},
        },
        "10": {
            "class_type": "SaveImage",
            "inputs": {"images": ["9", 0], "filename_prefix": "render"},
        },
    }


def _hidream_o1(
    *,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
    files: dict[str, str],
    cfg: float = 5.0,
    sampler: str = "dpmpp_2m_sde_gpu",
    scheduler: str = "normal",
    noise_scale: float = 8.0,
    **_ignored,
) -> dict:
    """HiDream-O1.

    Single file — the checkpoint carries the text encoder, so this needs one
    weight file despite being the most elaborate graph here. The separate
    Gemma 4 encoder in the official template belongs to its optional
    *Prompt Enhancement* stage, which rewrites the user's prompt through a
    text-generation pass and is not reproduced.

    Isolated from ``image_hidream_o1.json``, whose top level branches through
    ``ComfySwitchNode``s to serve reference-image editing as well. Every switch
    reads one boolean that defaults to false, and the false side is this path.

    Note the model splits: ``BasicScheduler`` takes the model *before* seam
    smoothing, while ``SamplerCustom`` takes it after. That is how the template
    wires it.
    """
    return {
        "1": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": files["checkpoint"]},
        },
        "2": {
            "class_type": "ModelNoiseScale",
            "inputs": {"model": ["1", 0], "noise_scale": noise_scale},
        },
        "3": {
            "class_type": "HiDreamO1PatchSeamSmoothing",
            "inputs": {
                "model": ["2", 0],
                "start_percent": 0.8,
                "end_percent": 1.0,
                "pattern": "single_shift",
                "passes": "ramp_2_4",
                "blend": "median",
                "strength": 1.0,
            },
        },
        "4": {
            "class_type": "BasicScheduler",
            "inputs": {
                "model": ["2", 0],
                "scheduler": scheduler,
                "steps": steps,
                "denoise": 1.0,
            },
        },
        "5": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": sampler}},
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["1", 1]},
        },
        # Unlike FLUX.2 and Z-Image, this runs at cfg 5 with a live negative
        # branch, so the user's negative prompt reaches it. The template leaves
        # the field empty the way an SDXL workflow does, not because it is unused.
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative, "clip": ["1", 1]},
        },
        "8": {
            "class_type": "EmptyHiDreamO1LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "9": {
            "class_type": "SamplerCustom",
            "inputs": {
                "model": ["3", 0],
                "add_noise": True,
                "noise_seed": seed,
                "cfg": cfg,
                "positive": ["6", 0],
                "negative": ["7", 0],
                "sampler": ["5", 0],
                "sigmas": ["4", 0],
                "latent_image": ["8", 0],
            },
        },
        "10": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["9", 0], "vae": ["1", 2]},
        },
        "11": {
            "class_type": "SaveImage",
            "inputs": {"images": ["10", 0], "filename_prefix": "render"},
        },
    }


BUILDERS: dict[str, Callable[..., dict]] = {
    "checkpoint": _checkpoint,
    "flux2": _flux2,
    "z-image": _z_image,
    "hidream-o1": _hidream_o1,
}

#: Roles each builder needs in its ``files`` mapping.
REQUIRED_ROLES: dict[str, tuple[str, ...]] = {
    "checkpoint": ("checkpoint",),
    "flux2": ("unet", "clip", "vae"),
    "z-image": ("unet", "clip", "vae"),
    "hidream-o1": ("checkpoint",),
}

#: Whether an architecture does anything with a negative prompt. False means the
#: UI should say so rather than leaving the user typing into a field that is
#: silently discarded.
USES_NEGATIVE: dict[str, bool] = {
    "checkpoint": True,
    "flux2": False,
    # Runs at cfg 1 with a zeroed-out negative branch, so a negative prompt
    # would have nothing to act on.
    "z-image": False,
    "hidream-o1": True,
}


def uses_negative(architecture: str) -> bool:
    return USES_NEGATIVE.get(architecture, True)


def supported() -> tuple[str, ...]:
    return tuple(BUILDERS)


def build(architecture: str = "checkpoint", **fields) -> dict:
    """Build a graph for ``architecture``.

    Raises :class:`KeyError` for an unknown architecture or a missing file
    role. Failing loudly here beats sending the engine a graph with an empty
    filename in it, which surfaces as an unhelpful validation error instead.
    """
    try:
        builder = BUILDERS[architecture]
    except KeyError:
        raise KeyError(
            f"no workflow builder for architecture {architecture!r}; "
            f"available: {', '.join(sorted(BUILDERS))}"
        ) from None

    files = fields.get("files") or {}
    missing = [role for role in REQUIRED_ROLES.get(architecture, ()) if not files.get(role)]
    if missing:
        raise KeyError(
            f"architecture {architecture!r} needs file roles "
            f"{', '.join(missing)} — got {sorted(files) or 'nothing'}"
        )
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
