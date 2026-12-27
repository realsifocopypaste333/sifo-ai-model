# Developer Guide

For the complete end-to-end engineering walkthrough—from a clean checkout and development environment to SQLite model storage, OLMo 3 import, native inference, orchestration, chat attachments, CI, and release packaging—see [Building SIFO from Scratch](17-Building-SIFO-from-Scratch.md).

## Work on the documented branch

The current development instructions in this wiki refer to `sifo-native-ai-002`.

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
~~~

Do not commit generated model databases, model weights, caches, private sessions, secrets or virtual environments.

## Development environment

Use Python 3.11 or newer. Create an isolated environment and install the development extra:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
~~~

## Optional dependency groups

The project keeps heavyweight and feature-specific dependencies out of the base installation. The current pyproject extras include:

| Extra | Purpose |
|---|---|
| `import` | Safetensors, NumPy, Zstandard, tokenizers and Hugging Face download tooling for checkpoint import. |
| `inference` | Native inference support such as NumPy, tokenizers, Zstandard and Jinja template rendering. |
| `reference` | Optional PyTorch/Transformers reference tooling for parity and validation. |
| `server` | FastAPI and Uvicorn server dependencies. |
| `vulkan` | The Python wgpu backend and associated runtime dependencies. |
| `websearch` | DDGS, yt-dlp, Deno integration, requests and py7zr for direct web/media search. |
| `dev` | pytest and Ruff. |
| `training` | Optional PyTorch, Transformers and PEFT experiment dependencies. |

Install only the extras needed for the task. The end-user installer manages its own private environment and installs the features required by that installer path.

For example, to install search and inference dependencies in a development environment:

~~~bash
python -m pip install -e '.[import,inference,server,vulkan,websearch,dev]'
~~~

## Quality checks

Run formatting/lint checks:

~~~bash
ruff check .
~~~

Run the test suite:

~~~bash
pytest -q
~~~

For a reference-comparison environment, install the optional reference extra before running its related tests:

~~~bash
python -m pip install -e '.[dev,reference]'
pytest -q
~~~

Vulkan hardware tests require a supported Vulkan loader, driver and adapter. A test skipped due to unavailable hardware is not evidence that the hardware path passed.

## Native model acceptance

The repository includes a full-checkpoint acceptance workflow for the selected OLMo 3 model. Read the workflow definition under `.github/workflows/` before changing model import, tensor mapping, runtime execution or model fixtures.

When a change affects inference, verify both:
- synthetic/unit tests for the affected operator or API contract;
- the relevant real-checkpoint acceptance path where available.

A short successful generation smoke test does not establish production response quality, throughput, low-memory qualification or support for all model configurations.

## Documentation workflow

When a user-facing feature changes:
1. Update the relevant wiki page.
2. Keep root README focused on the product and first steps.
3. State whether the capability is implemented, experimental or proposed.
4. Include reproducible commands and real failure conditions.
5. Avoid changing an old design document in a way that rewrites history without updating its status.

The source engineering notes remain in [docs/](../docs/). The wiki is the navigable explanation layer; source documents can provide additional implementation contracts.
