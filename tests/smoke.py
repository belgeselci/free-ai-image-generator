#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dependency-free checks for the parts that are easy to break.

Run with::

    python -m tests.smoke

Plain asserts and no test framework on purpose — the app has no third-party
dependencies and neither should its tests. Exits non-zero on the first failure.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Windows consoles default to a legacy code page that cannot print Cyrillic.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
else:  # pragma: no cover
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import i18n  # noqa: E402
from core import backends, catalog, gpu, jobs, workflow  # noqa: E402
from core.installer import fmt_bytes  # noqa: E402

_checks = 0
_failures: list[str] = []


def check(condition: bool, description: str) -> None:
    global _checks
    _checks += 1
    if condition:
        print(f"  ok   {description}")
    else:
        print(f"  FAIL {description}")
        _failures.append(description)


def section(title: str) -> None:
    print(f"\n{title}")


def test_translations() -> None:
    section("translations")
    reference = json.loads((ROOT / "i18n" / "en.json").read_text(encoding="utf-8"))
    declared = set(i18n.LANGUAGES)
    shipped = set(i18n.available_languages())
    check(declared == shipped, f"every declared language has a file ({len(shipped)})")

    for code in sorted(shipped):
        strings = json.loads((ROOT / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        check(
            set(strings) == set(reference),
            f"{code}.json has exactly the English key set",
        )
        check(
            all(isinstance(value, str) for value in strings.values()),
            f"{code}.json values are all strings",
        )
        # A placeholder dropped in translation silently breaks the message.
        mismatched = [
            key
            for key, value in strings.items()
            if _placeholders(value) != _placeholders(reference[key])
        ]
        check(not mismatched, f"{code}.json keeps every placeholder {mismatched[:3]}")

    i18n.set_language("tr")
    check(i18n.t("nav.generate") == "Üret", "Turkish lookup resolves")
    check(i18n.t("no.such.key") == "no.such.key", "missing key returns the key")
    check(
        "{" not in i18n.t("setup.progress_torch", backend="ROCm"),
        "placeholders get substituted",
    )
    check(
        i18n.t("setup.progress_torch") == i18n.t("setup.progress_torch"),
        "a missing placeholder does not raise",
    )
    i18n.set_language("zz")
    check(i18n.current_language() == "en", "unknown language falls back to English")

    # The product name lives in prose, so it is a global field rather than
    # something every call site has to remember to pass.
    i18n.set_language("en")
    check("{app}" in i18n.t("setup.intro"), "the app name is a placeholder, not baked in")
    i18n.set_globals(app="TestName")
    rendered = i18n.t("setup.intro")
    check(
        rendered.startswith("TestName") and "{app}" not in rendered,
        "a registered global reaches a string nobody passed fields to",
    )
    check(
        i18n.t("setup.intro", app="Override").startswith("Override"),
        "an explicit field still wins over the global",
    )
    i18n.set_globals(app="{app}")  # leave the reference intact for later checks

    # Any string using {app} must be reachable without the caller knowing about
    # it, or a forgotten keyword shows braces to the user.
    reference_globals = {"app"}
    for code in sorted(shipped):
        strings = json.loads((ROOT / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        stray = [
            key
            for key, value in strings.items()
            if reference_globals & _placeholders(value)
            and key not in ("setup.intro", "guide.how_it_works_b")
        ]
        check(not stray, f"{code}.json uses {{app}} only where expected {stray[:2]}")


def _placeholders(text: str) -> set[str]:
    import re

    return set(re.findall(r"\{(\w+)\}", text))


def test_backends() -> None:
    section("backends")
    check(bool(backends.all_backends()), "backends.json parsed")
    check(backends.exists("cpu"), "cpu backend is always present")

    for backend_id, backend in backends.all_backends().items():
        check(
            bool(backend.get("pip")),
            f"{backend_id} declares at least one platform recipe",
        )
        check(
            bool(backend.get("notes_key")),
            f"{backend_id} has a notes key",
        )
        # Notes must be translatable, or the UI shows a raw key to the user.
        i18n.set_language("en")
        key = backend["notes_key"]
        check(i18n.t(key) != key, f"{backend_id} notes key exists in en.json")

    check(
        backends.select({"vendor": "Unknown"}) == "cpu",
        "unknown hardware falls back to the CPU backend",
    )
    amd = {"vendor": "AMD", "gfx": "gfx1101"}
    picked = backends.select(amd)
    args = backends.pip_args(picked, amd)
    check(
        not any("{gfx}" in arg for arg in args),
        "the gfx placeholder is substituted, not left literal",
    )
    if backends.os_key() == "windows":
        check(picked == "amd-rocm-windows", "RDNA3 on Windows picks ROCm")
        check(
            backends.select({"vendor": "AMD", "gfx": None}) == "cpu",
            "AMD with no known architecture falls back rather than guessing",
        )

    state, required = backends.python_verdict("cpu", (3, 9, 0))
    check(state == "too_old" and required, "3.9 is rejected")
    check(backends.python_verdict("cpu", (3, 13, 0))[0] == "ok", "3.13 is accepted")
    check(
        backends.python_verdict("cpu", (3, 14, 1))[0] == "blocked",
        "3.14.1 is blocked (torchvision excludes it)",
    )
    check(
        backends.python_verdict("cpu", (3, 99, 0))[0] == "too_new",
        "a future version is reported as too new",
    )


def test_catalog() -> None:
    section("model catalog")
    models = catalog.installable()
    check(bool(models), "at least one installable model")
    supported = set(workflow.supported())
    for model in models:
        check(
            model.get("graph") in supported,
            f"{model['id']} points at a graph builder that exists",
        )
        check(not model.get("gated"), f"{model['id']} is not a gated repository")
        check(bool(model.get("license")), f"{model['id']} names its license")
        check(bool(model.get("files")), f"{model['id']} lists files")
        for entry in model["files"]:
            check(
                str(entry.get("url", "")).startswith("https://"),
                f"{model['id']} downloads over https",
            )
    check(catalog.default() is not None, "a default model is resolvable")
    for candidate in catalog.candidates():
        check(
            bool(candidate.get("blocked_on")),
            f"candidate {candidate['id']} explains what is missing",
        )

    # A typo in `dest` would map to a role no builder knows, and the failure
    # would only show up as a missing-role error at generation time.
    for entry in models + catalog.candidates():
        for spec in entry.get("files") or []:
            folder = str(spec.get("dest") or "checkpoints")
            check(
                folder in catalog.FOLDER_ROLES,
                f"{entry['id']} uses a known model folder ({folder})",
            )

    # Every installable model must supply the roles its architecture needs,
    # otherwise it resolves to a choice that cannot build a graph.
    for entry in models:
        architecture = entry.get("graph")
        needed = set(workflow.REQUIRED_ROLES.get(architecture, ()))
        got = {
            catalog.FOLDER_ROLES[str(spec.get("dest") or "checkpoints")][0]
            for spec in entry.get("files") or []
            if str(spec.get("dest") or "checkpoints") in catalog.FOLDER_ROLES
        }
        check(
            needed <= got,
            f"{entry['id']} supplies every role {architecture} needs "
            f"(missing {sorted(needed - got)})",
        )

    for entry in models + catalog.candidates():
        steps = entry.get("default_steps")
        if steps is not None:
            check(1 <= int(steps) <= 150, f"{entry['id']} default_steps is sane")
        cfg = entry.get("default_cfg")
        if cfg is not None:
            check(0 < float(cfg) <= 30, f"{entry['id']} default_cfg is sane")


def test_workflow() -> None:
    section("workflow")
    graph = workflow.build(
        "checkpoint",
        prompt="a fox",
        negative="",
        width=1024,
        height=896,
        steps=20,
        seed=42,
        files={"checkpoint": "model.safetensors"},
    )
    check(len(graph) == 7, "checkpoint graph has the expected node count")
    types = {node["class_type"] for node in graph.values()}
    check("KSampler" in types and "SaveImage" in types, "sampler and save nodes present")
    check(
        graph["5"]["inputs"] == {"width": 1024, "height": 896, "batch_size": 1},
        "latent size is wired through",
    )
    check(graph["3"]["inputs"]["seed"] == 42, "seed is wired through")
    check(
        bool(graph["7"]["inputs"]["text"]),
        "an empty negative prompt falls back to the default",
    )

    flux = workflow.build(
        "flux2",
        prompt="a fox",
        negative="ignored",
        width=1024,
        height=1024,
        steps=4,
        seed=7,
        files={"unet": "u.safetensors", "clip": "c.safetensors", "vae": "v.safetensors"},
    )
    flux_types = {node["class_type"] for node in flux.values()}
    for expected in (
        "UNETLoader", "CLIPLoader", "VAELoader", "CFGGuider", "Flux2Scheduler",
        "EmptyFlux2LatentImage", "RandomNoise", "SamplerCustomAdvanced",
    ):
        check(expected in flux_types, f"flux2 graph uses {expected}")
    check(flux["8"]["inputs"]["steps"] == 4, "flux2 steps reach the scheduler")
    check(flux["10"]["inputs"]["noise_seed"] == 7, "flux2 seed reaches RandomNoise")
    check(
        flux["12"]["inputs"]["samples"] == ["11", 0],
        "flux2 decodes SamplerCustomAdvanced's first latent output",
    )
    check(
        flux["5"]["inputs"]["text"] == "",
        "flux2 keeps the negative encoder empty, as upstream's template does",
    )

    zimage = workflow.build(
        "z-image",
        prompt="a fox",
        negative="ignored",
        width=1024,
        height=1024,
        steps=8,
        seed=99,
        files={"unet": "u.safetensors", "clip": "c.safetensors", "vae": "v.safetensors"},
    )
    zimage_types = {node["class_type"] for node in zimage.values()}
    for expected in (
        "UNETLoader", "CLIPLoader", "VAELoader", "ModelSamplingAuraFlow",
        "ConditioningZeroOut", "EmptySD3LatentImage", "KSampler",
    ):
        check(expected in zimage_types, f"z-image graph uses {expected}")
    check(
        zimage["2"]["inputs"]["type"] == "lumina2",
        "z-image loads its text encoder as lumina2, not flux2",
    )
    check(
        zimage["6"]["inputs"]["conditioning"] == ["5", 0],
        "z-image zeroes the positive conditioning for its negative branch",
    )
    check(
        zimage["8"]["inputs"]["sampler_name"] == "res_multistep",
        "z-image keeps the sampler its template specifies",
    )

    # Architectures that ignore the negative prompt must say so, or the UI
    # cannot warn the user that their text is being discarded.
    for architecture in workflow.BUILDERS:
        check(
            architecture in workflow.USES_NEGATIVE,
            f"{architecture} declares whether it uses a negative prompt",
        )

    # Every builder must accept every role its architecture declares.
    for architecture, roles in workflow.REQUIRED_ROLES.items():
        try:
            workflow.build(
                architecture,
                prompt="x",
                negative="",
                width=512,
                height=512,
                steps=4,
                seed=1,
                files={role: f"{role}.safetensors" for role in roles},
            )
            check(True, f"{architecture} builds with its declared roles")
        except Exception as exc:
            check(False, f"{architecture} builds with its declared roles ({exc})")

    try:
        workflow.build("no-such-architecture", prompt="x", files={})
        check(False, "unknown architecture raises")
    except KeyError:
        check(True, "unknown architecture raises")

    try:
        workflow.build("flux2", prompt="x", files={"unet": "u.safetensors"})
        check(False, "a missing file role raises instead of sending a broken graph")
    except KeyError:
        check(True, "a missing file role raises instead of sending a broken graph")


def test_filename_hardening() -> None:
    section("filename hardening")
    cases = {
        "../../etc/passwd": "passwd",
        "..": "image.png",
        "": "image.png",
        "render_00001_.png": "render_00001_.png",
        "a/b/c.png": "c.png",
        "sub\\dir\\x.png": "x.png",
    }
    for raw, expected in cases.items():
        got = jobs.safe_filename(raw)
        check(got == expected, f"{raw!r} -> {got!r}")
    tricky = jobs.safe_filename("C:\\Windows\\System32\\evil.dll")
    check("\\" not in tricky and "/" not in tricky, "no separators survive")


def test_gpu_detection() -> None:
    section("gpu detection")
    detected = gpu.detect()
    for field in ("name", "vendor", "gfx", "arch", "legacy", "all_names"):
        check(field in detected, f"detect() reports {field}")
    print(f"       this machine: {detected['vendor']} / {detected['name'] or '—'}"
          f" / {detected['gfx'] or '—'}")

    # Name -> architecture mapping, independent of the local machine.
    for name, expected in (
        ("AMD Radeon RX 7800 XT", "gfx1101"),
        ("AMD Radeon RX 7900 XTX", "gfx1100"),
        ("AMD Radeon PRO W7700", "gfx1101"),
        ("AMD Radeon RX 9070 XT", "gfx1201"),
        ("AMD Radeon RX 6800 XT", None),
    ):
        check(gpu._amd_gfx(name) == expected, f"{name} -> {expected}")
    check(gpu._nvidia_is_legacy("NVIDIA GeForce GTX 1080 Ti"), "GTX 1080 Ti is legacy")
    check(not gpu._nvidia_is_legacy("NVIDIA GeForce RTX 4070"), "RTX 4070 is not legacy")


def test_midjourney_prompts() -> None:
    section("midjourney prompts")
    from core import prompts as prompt_tools

    parsed = prompt_tools.parse_midjourney(
        "a red fox at night --ar 16:9 --stylize 250 --v 6"
    )
    check(parsed.text == "a red fox at night", f"parameters leave the text ({parsed.text!r})")
    check(parsed.aspect == (16, 9), "an aspect ratio is read")
    check(
        sorted(parsed.dropped) == ["--stylize 250", "--v 6"],
        f"parameters with no equivalent are reported, not silently eaten ({parsed.dropped})",
    )

    parsed = prompt_tools.parse_midjourney("x --no text, watermark --seed 42")
    check(parsed.negative == "text, watermark", "--no becomes the negative prompt")
    check(parsed.seed == 42, "--seed is read")

    parsed = prompt_tools.parse_midjourney("hot dog::2 sandwich::-1 mustard")
    check("(hot dog:2)" in parsed.text, f":: weights convert ({parsed.text!r})")
    check(
        parsed.negative == "sandwich",
        "a negative :: weight moves to the negative prompt, which is what it meant",
    )

    parsed = prompt_tools.parse_midjourney("https://cdn.midjourney.com/a/0_0.png a cat")
    check(parsed.images and "a cat" == parsed.text, "an image prompt URL is separated out")

    parsed = prompt_tools.parse_midjourney("a castle --frobnicate 3")
    check(
        parsed.unknown == ["--frobnicate 3"],
        "an unrecognised flag is reported as unknown, not as a known drop",
    )

    plain = "just a plain prompt, no flags"
    parsed = prompt_tools.parse_midjourney(plain)
    check(parsed.text == plain, "a prompt without parameters is left alone")
    check(not parsed.changed, "and reports that nothing changed")

    sizes = workflow.SIZE_PRESETS
    check(
        prompt_tools.nearest_size((16, 9), sizes) == (1344, 768),
        "16:9 maps to the widest preset",
    )
    check(
        prompt_tools.nearest_size((1, 1), sizes) == (1024, 1024),
        "1:1 maps to a square preset",
    )

    # A file, including the annotations people leave in these collections.
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "prompts.txt"
        path.write_text(
            "# my collection\n"
            "\n"
            "a fox --ar 16:9 --v 6\n"
            "a lighthouse --ar 16:9\n"
            "a mug --ar 1:1\n"
            "--ar 16:9\n",  # nothing but a parameter
            encoding="utf-8",
        )
        result = prompt_tools.import_file(path)
        check(len(result.prompts) == 3, f"three usable prompts read ({len(result.prompts)})")
        check(result.skipped == 3, f"comment, blank and empty lines skipped ({result.skipped})")
        check(result.aspect == (16, 9), "the majority aspect ratio wins")
        check(result.aspect_count == 2, f"and reports how many agreed ({result.aspect_count})")
        check(result.dropped == 1, "dropped parameters are counted across the file")


def test_client_offline_behaviour() -> None:
    section("engine client, with nothing listening")
    from core.comfy import ComfyClient

    # Port 1 is privileged and never has a ComfyUI on it.
    client = ComfyClient(port=1)
    check(client.alive(timeout=1) is False, "alive() reports False, does not raise")
    check(client.checkpoints() == [], "checkpoints() degrades to an empty list")
    check(client.available_files("UNETLoader", "unet_name") == [], "available_files() too")

    state, image = client.outcome("nonexistent")
    check(
        state == "unreachable",
        f"outcome() distinguishes a dead engine from a slow one (got {state!r})",
    )
    check(image is None, "no image comes back from a dead engine")

    from core import catalog

    check(catalog.resolve_installed(client) == [], "no models resolve without an engine")


def test_formatting() -> None:
    section("helpers")
    check(fmt_bytes(512) == "512 B", "bytes")
    check(fmt_bytes(1536) == "2 KB", "kilobytes")
    check(fmt_bytes(6.94 * 1024**3).endswith("GB"), "gigabytes")


def main() -> int:
    for test in (
        test_translations,
        test_backends,
        test_catalog,
        test_workflow,
        test_filename_hardening,
        test_gpu_detection,
        test_midjourney_prompts,
        test_client_offline_behaviour,
        test_formatting,
    ):
        test()

    print(f"\n{_checks} checks, {len(_failures)} failed")
    for failure in _failures:
        print(f"  - {failure}")
    return 1 if _failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
