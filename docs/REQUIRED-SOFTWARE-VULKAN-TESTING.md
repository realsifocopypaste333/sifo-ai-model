# Mandatory Software-Vulkan Test and Acceptance Workflow

**Status: normative / required for runtime acceptance.** This document defines the common test route for SIFO model-runtime changes. A passing unit-test suite alone is not proof that native inference, the browser chat, or Knowledge Memory works end to end.

## 1. Non-negotiable rules

1. All model-inference tests MUST execute through the Vulkan compute API. CI software qualification MUST use Mesa Vulkan (llvmpipe/Lavapipe); it is not CPU inference.
2. CPU-only model arithmetic, silent fallback to CPU/NumPy, OpenGL, SwiftShader, or another non-Vulkan compute backend is forbidden. If Vulkan initialization or a required Vulkan operation fails, the test MUST fail clearly.
3. The canonical software-Vulkan acceptance workflow is [`.github/workflows/real-vulkan-chat.yml`](../.github/workflows/real-vulkan-chat.yml) and MUST run for pushes to **every branch** and pull requests targeting **every branch**. Do not add a branch allowlist or restrict this gate to `master`. Manual `workflow_dispatch` remains available.
4. This policy applies to all active and future development branches. A branch must contain this workflow definition (for example, by merging or rebasing the updated `master`) for GitHub Actions to discover and run it there. The tested code is the exact commit from that branch's push or pull request.
5. The canonical acceptance is additive to unit, static, shader, parity, and frontend tests. Those tests MUST NOT be described as a replacement for the real software-Vulkan chat acceptance.
6. A software-Vulkan pass qualifies the software Vulkan path only. It MUST NOT be reported as physical AMD/NVIDIA/Intel GPU qualification or hardware performance qualification.

## 2. Canonical CI environment

The workflow runs on Ubuntu 24.04 and installs Mesa Vulkan userspace and Vulkan tools. The required environment is:

| Variable | Required value |
|---|---|
| `WGPU_BACKEND_TYPE` | `Vulkan` |
| `SIFO_VULKAN_ALLOW_SOFTWARE` | `1` |
| `SIFO_REQUIRE_VULKAN` | `1` |
| `SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB` | `4096` |
| `PYTHONUNBUFFERED` | `1` |

The workflow installs the native inference, Vulkan, import and development dependencies. It imports the pinned OLMo 3 checkpoint into a temporary SQLite model store. It uses deterministic generation settings and a bounded tensor cache so the acceptance is repeatable and its memory use is controlled.

## 3. Required end-to-end test sequence

The canonical workflow MUST execute these stages in order (Chromium installation may run concurrently with native inference as implemented in the workflow):

1. **Checkout and Vulkan provisioning** — checkout the exact commit under test; install `libvulkan1`, `mesa-vulkan-drivers`, and `vulkan-tools`; record the Vulkan summary.
2. **Native dependencies** — install the project's development, import, inference, and Vulkan dependency groups plus Playwright.
3. **Real model import** — download the pinned OLMo 3 weights and import them into SQLite using `model-setup-native-olmo3`.
4. **Native Vulkan inference** — run `model-generate-olmo3` with `--backend vulkan`, deterministic sampling, bounded context/cache, and a runtime profile JSON. Preserve the full log.
5. **Response assertions** — require exactly one structured response, the expected OLMo 3 chat format, at least four generated tokens, and visible non-trivial response text. Any missing or malformed response fails the gate.
6. **Native Web Chat service** — start the SIFO native server against the imported SQLite model using Vulkan and verify its status endpoint.
7. **Real browser chat** — run the Chromium Playwright acceptance test and verify that the browser displays the actual native model answer, not a mock or canned response.
8. **Wikipedia + Knowledge Memory acceptance** — use the real Web Chat browser flow to capture the Ayumi Wikipedia article, save and review the memory, retrieve reviewed memory, and obtain a native model answer grounded in the retrieved record.
9. **Cleanup and evidence** — stop the server even on failure, then upload the logs, runtime profile, service status, and Ayumi/memory timing JSON as workflow artifacts.

The two browser acceptance tests are:
- `tests/real_native_webchat_acceptance.py::test_chromium_displays_real_native_inference_answer`
- `tests/real_wikipedia_memory_webchat_acceptance.py`

## 4. Required timing and evidence

A successful run MUST retain enough evidence to report measured values, not estimates. Where emitted by the runtime/profile or acceptance JSON, report:

- model download/import and setup duration;
- dependency and Vulkan initialization duration (separately where timestamps permit);
- inference start, time to first token (TTFT), generation duration, generated-token count, and tokens/second;
- Web Chat server startup/readiness and Chromium acceptance duration;
- Wikipedia search/article extraction duration;
- Knowledge Memory save, review, retrieval, and final native-answer durations;
- total end-to-end elapsed time.

Use the actual timestamps and JSON fields in the uploaded artifact. If a metric is absent, label it **not measured/not emitted**; do not infer or fabricate it. Token throughput must state its calculation basis (generated tokens divided by measured generation seconds). Keep raw logs and JSON as the source of truth.

The workflow uploads artifact **`sifo-real-vulkan-chat`** (retention configured in the workflow) with these expected files:

- `sifo-vulkan-chat.log`
- `sifo-vulkan-chat-profile.json`
- `sifo-native-webchat.log`
- `sifo-webchat-status.json`
- `sifo-ayumi-wikipedia-memory-timing.json`

A run is not fully evidenced if the required artifact is missing or the relevant measurements cannot be recovered. Investigate the failure; do not mark the acceptance complete based only on an earlier step passing.

## 5. Pass/fail and reporting

The end-to-end acceptance is **PASS** only when every required stage succeeds, the browser tests prove real native inference and reviewed-memory retrieval, and the logs/artifacts are retained. Any failed stage, missing visible answer, invalid backend, CPU inference fallback, or missing required evidence is **FAIL / INCOMPLETE**.

Every test report or release note covering runtime acceptance MUST state:

- exact commit SHA, branch, workflow run URL, and event;
- software Vulkan implementation (Mesa llvmpipe/Lavapipe);
- per-stage pass/fail result;
- measured timing values with units and their evidence source;
- artifact availability;
- explicit statement that physical-GPU qualification is separate and is not established by this run.

Unit tests, shader smoke tests, reference parity, and frontend-only tests remain valuable and MUST continue to run. They are necessary checks where applicable, but they do not replace this canonical real-model software-Vulkan acceptance for changes to inference, Vulkan execution, model import, native serving, Web Chat, or Knowledge Memory.

## 6. Local reproduction

The authoritative command sequence and environment are maintained in the workflow itself. Prefer running the workflow on `master` so the tested commit, runner environment, logs, and artifacts are reproducible and reviewable. Do not copy a stale workflow into a separate script or weaken the assertions to make a run pass.

For implementation details, consult the workflow YAML and the two acceptance test files listed above.
