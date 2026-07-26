# Contributing

Three kinds of contribution are designed to be self-contained: a translation, a
GPU backend, and a model architecture. None of them should require touching
unrelated code, and each is described below.

Before opening a pull request:

```bash
python -m tests.smoke      # must pass
python -m tests.ui_smoke   # needs a display; must pass
```

House style: standard library only. The app must launch on a fresh Python with
nothing installed — that is the promise the setup wizard rests on, so a new
runtime dependency needs a very good reason.

---

## Adding a language

1. Copy `i18n/en.json` to `i18n/<code>.json` and translate the **values**. Leave
   every key exactly as it is.
2. Add your code to `LANGUAGES` in `i18n/__init__.py`, with the language name
   written in that language (`"pl": "Polski"`).
3. If the language is commonly detected under a localised name on Windows —
   `locale.getlocale()` returning `"Polish_Poland"` rather than `pl-PL` — add it
   to `_WINDOWS_LOCALE_NAMES` too.
4. Run `python -m tests.smoke`. It checks that your file has exactly the English
   key set and that every `{placeholder}` survived translation. A dropped
   placeholder is the most common mistake and the test will catch it.

Notes on translating this app:

- `{placeholder}` names are substituted at runtime. Move them around the
  sentence as your grammar needs, but do not rename or remove them.
- Keys under `backend.*` describe hardware and drivers. Product names — CUDA,
  ROCm, XPU, Adrenalin, RDNA — stay in English.
- Keys under `guide.*` are prose and can be adapted rather than translated
  literally, as long as the advice stays the same.
- Machine-translated text is accepted as a starting point if you say so in the
  PR. It is better than no language at all, and native speakers can refine it.

## Adding or updating a GPU backend

Everything lives in [`backends.json`](backends.json) — no Python changes needed
for a new install recipe.

```json
"my-backend": {
  "label": "Vendor Runtime 1.2",
  "notes_key": "backend.my_backend.notes",
  "docs": "https://official-install-page",
  "python": { "min": [3, 10], "max": [3, 14], "blocked": ["3.14.1"] },
  "pip": {
    "windows": ["--index-url", "https://...", "torch", "torchvision"],
    "linux":   ["--index-url", "https://...", "torch", "torchvision"]
  },
  "comfy_args": [],
  "portable": { "windows": "ComfyUI_windows_portable_x.7z" }
}
```

Then:

1. Add `backend.my_backend.notes` to **every** `i18n/*.json`. `tests/smoke.py`
   fails if a backend's notes key is missing from English, and the UI would
   otherwise show a raw key to the user.
2. Teach `core/backends.py:select()` when to choose it, if detection needs to
   change. Keep the bias towards falling back to CPU: a wrong GPU backend fails
   *after* a multi-gigabyte download, while CPU merely runs slowly.
3. If it is an AMD architecture, add the marketing-number mapping to
   `_RADEON_GFX` in `core/gpu.py` and a case to the mapping test.

**Updating an existing recipe** — a new CUDA version, a moved index URL — is
usually a one-line change to `backends.json`. Those PRs are very welcome; this
information goes stale every few months. Please say where you verified it: the
PyTorch selector data, the vendor's install page, or the index listing itself.

`_retired` at the bottom of the file records backends that were deliberately
dropped and why. Read it before re-adding one.

## Adding a model architecture

This is the highest-value contribution right now. Three models are researched,
license-checked and verified downloadable without an account, but cannot be
offered because there is no workflow builder for their graph shape. They are in
[`models.json`](models.json) under `candidates`, each with a `blocked_on` field
saying exactly what is missing.

1. Write a builder in `core/workflow.py`:

   ```python
   def _flux2(*, prompt, negative, width, height, steps, seed, model, **_):
       return { ... ComfyUI graph as a dict ... }

   BUILDERS = {"checkpoint": _checkpoint, "flux2": _flux2}
   ```

   Every builder takes the same keyword arguments and returns a graph in
   ComfyUI's API format — node id to `{"class_type", "inputs"}`. The easiest way
   to get one right is to build the workflow in ComfyUI's own UI, export it with
   *Save (API format)*, and translate that.

2. Move the entry from `candidates` to `models` in `models.json`, set
   `"graph": "flux2"`, and drop `blocked_on`.

3. Run both test files. `tests/smoke.py` checks that every installable model
   points at a builder that exists, is not a gated repository, names a license
   and downloads over https.

4. **Test a real generation** before opening the PR, and say in the description
   which GPU and backend you tested on. An untested graph is worse than a
   missing one — it fails after the user has downloaded several gigabytes.

## Adding a model

Only add models that download **without an account**. Gated Hugging Face
repositories return HTTP 401 to an anonymous request, and the wizard would fail
partway through a large transfer.

Check gating properly:

```bash
curl -s https://huggingface.co/api/models/<owner>/<repo> | grep -o '"gated":[^,]*'
```

Do **not** test by fetching the repository's README — that returns 200 even for
gated repositories, which makes it look accessible when it is not.

Also record, honestly:

- `license` and `license_url`
- `commercial`: our reading of whether commercial use is allowed. Some licenses
  look permissive but cap revenue, or oblige whoever deploys the model to run
  content classifiers. If that is the case, say so in `notes` — a download
  button is the wrong place to hide an obligation.
- `vram_gb` and the per-file `size_mb`

`_rejected` at the bottom of `models.json` records models that were considered
and turned down, with the reason.

## Reporting a bug

Include the **About** tab's hardware summary — detected card, chosen backend,
architecture. That plus the OS and Python version answers most of what anyone
would ask first. If a setup step failed, the Setup tab's status line holds the
error and the copy button gives the exact command that failed.
