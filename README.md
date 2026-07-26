# Free AI Image Generator

**Local AI image generation with a setup wizard that actually sets things up.**

A small desktop app for generating images on your own GPU. It talks to
[ComfyUI](https://github.com/Comfy-Org/ComfyUI) running on your machine — and
if you do not have ComfyUI, PyTorch or a model, it detects your graphics card
and installs the right ones for you.

No account, no credits, no per-image cost, no upload. Six languages.

[Türkçe README](README.tr.md)

One prompt, the four models it ships with, all generated on the same machine —
*a red fox on wet asphalt at night, neon reflections, shallow depth of field,
cinematic*:

| FLUX.2 klein 4B · 4 steps · 20 s | Stable Diffusion XL · 24 steps · 100 s |
|---|---|
| ![Fox generated with FLUX.2 klein](docs/showcase/flux2-klein-fox.jpg) | ![Fox generated with Stable Diffusion XL](docs/showcase/sdxl-fox.jpg) |
| **HiDream-O1 · 40 steps · 120 s** | **Z-Image Turbo · 8 steps · 186 s** |
| ![Fox generated with HiDream-O1](docs/showcase/hidream-fox.jpg) | ![Fox generated with Z-Image Turbo](docs/showcase/z-image-fox.jpg) |

---

## Why this exists

Running Stable Diffusion locally is free. Getting to the point where it runs is
not: you have to work out whether your card wants CUDA, ROCm or XPU, which of
four CUDA builds matches your GPU generation, which Python versions have wheels
this month, and which model you are actually allowed to download without an
account.

This answers those questions by looking at your machine, and then does the
install. That is the whole point of the project. Everything else — the queue,
the gallery, the themes — is the part that was easy.

## What it does

- **Detects your GPU** on Windows, Linux and macOS and picks a matching backend
- **Installs the engine for you** — on Windows it fetches the official prebuilt
  ComfyUI archive for your card, which already contains Python and PyTorch; on
  Linux and macOS it clones ComfyUI and builds a virtual environment
- **Downloads a model** and tells you its license *before* you commit to several
  gigabytes
- **Queues prompts** — paste fifty lines, start it, walk away
- **Pairs images** — the same scene as a wide shot and a close-up, sharing a seed
- **Collects everything** in one folder and one gallery
- **Speaks English, Turkish, Spanish, German, French and Russian**, picked up
  from your system language on first run
- **Runs on the standard library alone.** No `pip install` before first launch

## What it is not

It is not a node editor, and it does not try to be. ComfyUI already is one, and
it is excellent. This is the front end for the case where you just want to type
a sentence and get a picture. If you need ControlNet graphs and custom samplers,
open ComfyUI directly — the two coexist fine and share the same models folder.

## Screenshots

| Setup — detects the card, installs what is missing | Generate |
|---|---|
| ![Setup tab](docs/screenshots/setup-tab.png) | ![Generate tab](docs/screenshots/generate-tab.png) |

![Gallery](docs/screenshots/gallery-tab.png)

## Requirements

- **Python 3.10 – 3.14** (3.13 recommended; 3.14.1 exactly is rejected, see below)
- **Tkinter**, which ships with Python on Windows and macOS. On Linux:
  `sudo apt install python3-tk` or your distribution's equivalent
- **About 12 GB of free disk space** for the engine and one model
- A GPU is optional. Without one it falls back to the CPU and takes minutes per
  image instead of seconds

## Quick start

```bash
git clone https://github.com/belgeselci/free-ai-image-generator.git
cd free-ai-image-generator
python app.py
```

On Windows you can double-click `start.bat` instead; on Linux and macOS,
`./start.sh`.

Then open the **Setup** tab and press **Install engine**. When the status dot in
the top right turns green, go to **Generate**, type a prompt, and add it to the
queue.

## GPU support

| Your card | Backend | How the engine is installed |
|---|---|---|
| NVIDIA, RTX 20 series and newer | CUDA 13.0 | Prebuilt archive (Windows) or venv |
| NVIDIA GTX 900 / 10 series, Titan V | CUDA 12.6 | Prebuilt archive (Windows) or venv |
| AMD RDNA 3 / 3.5 / 4 (RX 7000, 8000S, 9000) | ROCm 7.14 | Prebuilt archive (Windows) or venv |
| AMD, older than RDNA 3, on Windows | CPU | ROCm for Windows does not cover these |
| AMD on Linux | ROCm 7.2 | venv |
| Intel Arc, recent Arc integrated | XPU | Prebuilt archive (Windows) or venv |
| Apple Silicon, macOS 14+ | Metal (MPS) | venv |
| Anything else | CPU | venv |

Two notes worth being straight about:

- **AMD on Windows is officially "the architecture is supported".** AMD's own
  documents disagree about which exact card models are validated: the ROCm
  compatibility matrix lists fewer than the HIP SDK requirements page and fewer
  than AMD's own build project marks release-ready. The wheels exist and work,
  but if you are on an RDNA 3 card that is not in AMD's validated list, you are
  slightly off the supported path.
- **`torch-directml` is not offered.** It has not been updated since September
  2024, it pins `torch==2.4.1`, which no longer resolves against current
  ComfyUI dependencies, and ComfyUI's own source prints a warning telling you
  not to use it.

Install commands live in [`backends.json`](backends.json), not in code. When a
vendor moves an index URL, that file is the only thing that needs changing.

**Already have an engine?** The app connects to whatever is listening on the
engine port, however it was started — a ComfyUI you installed yourself, the
official Desktop app, or one running inside WSL2. Point the Setup tab at an
existing folder with *Choose an existing install* if you also want the app to be
able to start and stop it. WSL2 is deliberately not one of the wizard's install
paths; [the research notes](docs/gpu-backend-research-2026-07-24.md) explain why.

## Models

A model is only offered once it clears three bars: the weights download without
an account, a workflow graph exists for it, and somebody has generated a real
image with it.

| Model | License | Download | Steps | One 1024² image | Notes |
|---|---|---|---|---|---|
| **FLUX.2 klein 4B (fp8)** | Apache-2.0 | 8.3 GB | 4 | **20 s** | Recommended. Distilled, so it is by far the quickest. No negative prompt. Not on macOS — fp8 cannot compute on MPS |
| Stable Diffusion XL 1.0 | OpenRAIL++-M | 6.6 GB | 24 | 100 s | Single file, runs everywhere including Apple Silicon, unmatched LoRA and ControlNet ecosystem |
| HiDream-O1-Image (fp8) | **MIT** | 8.1 GB | 40 | 120 s | The cleanest license of the four, and one file. Natively 2048², holds up well at 1024². Uses a negative prompt. Not on macOS |
| Z-Image Turbo | Apache-2.0 | 19.3 GB | 8 | 186 s | The most photorealistic, and the second model Apple Silicon can run. Largest download and, despite the name, the slowest here. No negative prompt |

Timings are measured, not estimated: RX 7800 XT on ROCm, first image of a
session, model load included. They will differ on your hardware — treat them as
the ratio between the four, not as a benchmark.

On macOS the three fp8 and quantised entries are filtered out automatically, and
SDXL and Z-Image are what remains.

The `candidates` list in [`models.json`](models.json) is empty for the first
time — everything that was researched and license-checked now ships. Plenty of
other architectures exist (SD 3.5, Qwen-Image, Chroma, the FLUX.1 line), and
adding one is a self-contained contribution: see
[docs/model-architectures.md](docs/model-architectures.md), which documents how
to get a correct graph out of the templates ComfyUI itself ships instead of
guessing at it. Models are rejected for licensing reasons too — `_rejected` at
the bottom of `models.json` records which, and why.

Model licenses are the model's own. The app shows the license and whether
commercial use is allowed next to each download button, but read the license
yourself — some permissive-looking models cap revenue or oblige you to deploy
content classifiers.

## Python versions

`torchvision` excludes Python **3.14.1** exactly, so the app refuses it with an
explanation rather than letting pip fail halfway through an install. 3.10 to
3.14 otherwise; 3.13 is what upstream ComfyUI ships for most backends and 3.12
for AMD.

## Privacy

Prompts and images never leave your machine. The only network traffic the app
makes is downloading the engine and the models you ask for, and checking
whether the local engine is running. There is no telemetry, no update check and
no account.

## How it works

```
app.py           entry point
core/            no Tkinter in here — importable and testable on its own
  gpu.py         hardware detection, Windows / Linux / macOS
  backends.py    hardware  ->  install recipe, from backends.json
  installer.py   the wizard: download, extract, venv, pip, model
  engine.py      find / launch / stop a ComfyUI install
  comfy.py       HTTP client for the local engine
  workflow.py    ComfyUI graphs, one builder per model architecture
  jobs.py        the generation queue
  catalog.py     models.json, filtered to what this build can run
ui/              Tkinter only — imports core, never the other way round
i18n/            one flat JSON file per language
backends.json    GPU backend install recipes
models.json      model catalog with licenses
tests/           dependency-free checks: python -m tests.smoke
```

Worker threads never touch a widget. They push events onto a queue that a Tk
timer drains, so every widget call happens on the main thread.

## Tests

```bash
python -m tests.smoke      # translations, backends, catalog, graphs, hardening
python -m tests.ui_smoke   # builds every tab in every language and theme
python -m tests.live       # generates a real image through the UI
```

No test framework needed — the app has no third-party dependencies and neither
do its tests.

The first two need nothing but Python. `tests.live` needs an engine running with
a model installed and skips cleanly when there is none; it drives the actual tabs
— pick a model, add a prompt, start the queue, wait for the gallery — using a
temporary config and image folder so it leaves your own alone. It is the check
worth running after adding a model architecture, because it covers the wiring
between the UI and the core that the other two cannot reach.

## Troubleshooting

**The status dot is red.** The engine is not running. Setup tab → Start engine.

**The engine will not start.** The Setup tab's copy button gives you the exact
command to run by hand. Run it in a terminal and read the error.

**Images come out as noise.** Almost always the prompt, not the settings.
Describe the subject, then the setting, then the style and lighting.

**The first image is very slow.** The model is being loaded into memory. Later
images in the same session are much faster.

**An install failed halfway.** Nothing is left half-written; downloads resume
where they stopped. Press Install again.

## Contributing

Translations, GPU backends and model architectures are all designed to be
added without touching unrelated code. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) for the code in this repository.

Not covered by it: ComfyUI (GPL-3.0), PyTorch and the vendor GPU runtimes, and
any model weights you download. Each carries its own license.
