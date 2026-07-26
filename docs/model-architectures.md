# Model architectures

Each model family needs a workflow graph. This file records the graphs that are
implemented, the ones that are verified but not yet wired up, and how to work
out a new one without guessing.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the mechanics of adding a builder.

## Where to get a graph, instead of guessing

ComfyUI ships official templates for every architecture it supports. After the
setup wizard has installed the engine, they are on disk:

```
engine/ComfyUI_windows_portable/python_embeded/Lib/site-packages/
    comfyui_workflow_templates_json/templates/
```

484 templates in the 0.28.0 build. Useful ones are named `image_<family>*.json`
— `image_flux2_klein_text_to_image.json`, `image_z_image_turbo.json`,
`image_hidream_o1.json`.

Two things to know about reading them:

1. They are in the **frontend** format (`nodes`, `links`, `widgets_values`), not
   the API format this app sends (`{node_id: {class_type, inputs}}`).
2. Newer templates wrap the real graph in a **subgraph**, so the top level shows
   only a node whose `type` is a UUID. The actual topology is under
   `definitions.subgraphs[*].nodes`. Links there are dicts
   (`{id, origin_id, origin_slot, …}`), while top-level links are arrays — a
   parser has to handle both shapes.

Then confirm every input name against the running engine rather than trusting
widget order:

```bash
curl -s http://127.0.0.1:8188/api/object_info/Flux2Scheduler
```

That returns required inputs, their types and the enum values a combo accepts.
It is the authority — if a node was renamed upstream, this is where you find out.

## Implemented

### `checkpoint` — SD 1.5 / SD 2.x / SDXL and fine-tunes

One file supplies model, text encoder and VAE. Seven nodes:

```
CheckpointLoaderSimple ──┬─[0] MODEL ────────────────┐
                         ├─[1] CLIP ─┬─ CLIPTextEncode (positive) ─┐
                         │           └─ CLIPTextEncode (negative) ─┤
                         └─[2] VAE ──────────────┐                 │
EmptyLatentImage ─────────────────────────────┐  │                 │
                                              ▼  │                 ▼
                                        KSampler ◀─────────────────┘
                                              │  │
                                       VAEDecode ◀┘
                                              │
                                       SaveImage
```

`KSampler` carries seed, steps, cfg 7.0, `dpmpp_2m` / `karras`, denoise 1.0.

### `flux2` — FLUX.2 klein 4B and 9B

Topology taken from `image_flux2_klein_text_to_image.json`, every input name
confirmed against a running 0.28.0 engine, and verified by generating a real
image: 1024×1024 in 4 steps, 20 seconds on an RX 7800 XT through ROCm.

```
UNETLoader(unet_name, weight_dtype="default")        -> MODEL
CLIPLoader(clip_name, type="flux2")                  -> CLIP
VAELoader(vae_name)                                  -> VAE

CLIPTextEncode(text=prompt,  clip)                   -> positive CONDITIONING
CLIPTextEncode(text="",      clip)                   -> negative CONDITIONING
CFGGuider(model, positive, negative, cfg)            -> GUIDER
KSamplerSelect(sampler_name="euler")                 -> SAMPLER
Flux2Scheduler(steps, width, height)                 -> SIGMAS
EmptyFlux2LatentImage(width, height, batch_size=1)   -> LATENT
RandomNoise(noise_seed)                              -> NOISE

SamplerCustomAdvanced(noise, guider, sampler, sigmas, latent_image) -> LATENT[0]
VAEDecode(samples, vae)                              -> IMAGE
SaveImage(images, filename_prefix)
```

Notes:

- **No negative prompt in the usual sense.** The template passes an *empty*
  `CLIPTextEncode` as the negative. Feeding the user's negative prompt in would
  be a change in behaviour from upstream's own template, not a free win — test
  before doing it.
- `SamplerCustomAdvanced` has two LATENT outputs; take `[0]`.
- **Base and distilled want different numbers.** The template ships two
  subgraph definitions, one per variant, and they disagree on exactly the two
  values that matter:

  | Variant | File | Steps | CFG |
  |---|---|---|---|
  | base | `flux-2-klein-base-4b.safetensors` | 20 | 5 |
  | distilled | `flux-2-klein-4b.safetensors` | 4 | 1 |

  Same graph, same sampler (`euler`). This is why `cfg` is carried per model in
  `models.json` (`default_cfg`) rather than hard-coded in the builder: a
  builder is per *architecture*, and these two share one.
- The template references bf16 files (`flux-2-klein-base-4b.safetensors`,
  `qwen_3_4b.safetensors`). The fp8 variants in our catalogue are the same
  graph with different filenames.

Getting here needed a refactor as much as a graph. The app used to carry one
model name per job and fill its dropdown from `client.checkpoints()`, which
lists only `models/checkpoints`; FLUX.2 needs three files from three folders.
Jobs now carry a role→filename mapping, `ModelChoice` is the unit the UI passes
around, and installed models are resolved by asking each loader node what it
offers. Anything multi-file inherits that work.

## Verified, not yet implemented

### `z-image` and `hidream-o1`

Templates confirmed present — `image_z_image_turbo.json`,
`image_z_image_int8.json`, `image_hidream_o1.json`,
`image_hidream_o1_dev.json` — but topology not yet extracted. Same method as
above. Both are multi-file, so they are behind the same refactor.

## Adding defaults per model

`models.json` entries already carry `default_steps` and `default_size`. A model
with a distinctive sampler or cfg should carry those too rather than having the
builder hard-code them — a builder is per *architecture*, and two models sharing
an architecture can still want different numbers.
