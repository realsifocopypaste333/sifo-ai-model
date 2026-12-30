# Real OLMo 3 Chat Runner — Vulkan Software Test

This page documents the reproducible GitHub Actions runner used to test an actual SIFO-native OLMo 3 response. It is both an implementation reference for the runner setup and an integration test; it is not a mock-graph or shader-only smoke test.

## Scope

The workflow is defined in [`.github/workflows/real-vulkan-chat.yml`](../.github/workflows/real-vulkan-chat.yml) and runs on Ubuntu 24.04. It:

1. Checks out branch `sifo-ai-native-004`.
2. Installs Mesa Vulkan software drivers and Vulkan tools.
3. Installs SIFO with its import, inference and Vulkan extras.
4. Downloads the pinned OLMo 3 1B Stage 4 Instruct checkpoint and imports/verifies it in a fresh SQLite database.
5. Sends the prompt `What is GNU/Linux OS? Answer clearly and briefly.` to `model-generate-olmo3` with the Vulkan backend explicitly selected.
6. Uploads the generated output log and runtime profile as the `sifo-real-vulkan-chat` workflow artifact.

The runner sets `WGPU_BACKEND_TYPE=Vulkan`, `SIFO_VULKAN_ALLOW_SOFTWARE=1`, and `SIFO_REQUIRE_VULKAN=1`. Software Vulkan is provided by Mesa (Lavapipe/llvmpipe). This is a software Vulkan test, not a physical-GPU performance claim. CPU fallback for model arithmetic is not permitted.

## Run it

- Open the [real Vulkan chat workflow](https://github.com/realsifocopypaste333/sifo-ai-model/actions/workflows/real-vulkan-chat.yml).
- Select **Run workflow** and branch `sifo-ai-native-004`, or push a commit to that branch to trigger it.
- Open the run and inspect each step. The important steps are **Download and import pinned OLMo 3 weights into SQLite** and **Run a real model chat prompt through Vulkan**.
- Download the `sifo-real-vulkan-chat` artifact to inspect the raw answer and runtime profile.

Equivalent inference command after a successful model setup:

```bash
python -m sifo.cli model-generate-olmo3 \
  --db /tmp/sifo-home/models/olmo3-native.sqlite3 \
  --prompt "What is GNU/Linux OS? Answer clearly and briefly." \
  --max-tokens 32 \
  --context-tokens 256 \
  --tensor-cache-mib 8 \
  --backend vulkan \
  --profile-json /tmp/sifo-vulkan-chat-profile.json
```

## What counts as a pass

A successful workflow must complete model download/import/verification and the real generation step. The generation command also checks that its mandatory Vulkan operator dispatch counters are non-zero. A Vulkan shader-dispatch test alone, a synthetic graph fixture, or a successful package installation is not evidence of a real model response.

Inspect the uploaded log for the exact generated text and the profile for elapsed generation time, selected adapter/capabilities, Vulkan counters and model-cache statistics. The current runner records total generation elapsed time; it does **not yet separately measure time-to-first-character/token or report a dedicated character count**. Do not claim those metrics until instrumentation is added.

## Current run status

The runner was added to branch `sifo-ai-native-004` in commit `c896c3920b562986f2350b894e8b1dad2a38cf82`. GitHub Actions run [52765622323](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52765622323) was observed progressing through Mesa setup and dependency installation, then downloading/importing the pinned checkpoint. Its final inference result must be checked in Actions before this test is marked passed.

The workflow artifact is retained for seven days. The runner uses a fresh temporary database and does not alter a developer's local model store or start/modify an Ollama daemon.

## Related references

- [Vulkan software qualification](24-P6-Software-Vulkan-Mesa.md)
- [Vulkan GPU-resident inference](23-Vulkan-GPU-Resident-Inference.md)
- [Native inference implementation](../docs/OLMO-INFERENCE.md)
- [Vulkan shader specification](../docs/VULKAN-SHADER-SPEC.md)
