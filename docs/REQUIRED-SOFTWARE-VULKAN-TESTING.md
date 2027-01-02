# Mandatory Software-Vulkan Test and Acceptance Workflow

**Status: normative / required for runtime acceptance.** This document defines the common test route for SIFO model-runtime changes. A passing unit-test suite alone is not proof that native inference, the browser chat, or Knowledge Memory works end to end.

## 1. Non-negotiable rules

1. All model-inference tests MUST execute through the Vulkan compute API. CI software qualification MUST use Mesa Vulkan (llvmpipe/Lavapipe); it is not CPU inference.
2. CPU-only model arithmetic, silent fallback to CPU/NumPy, OpenGL, SwiftShader, or another non-Vulkan compute backend is forbidden. If Vulkan initialization or a required Vulkan operation fails, the test MUST fail clearly.
3. The canonical software-Vulkan acceptance workflow is [`.github/workflows/real-vulkan-chat.yml`](../.github/workflows/real-vulkan-chat.yml) and MUST run for pushes to **every branch** and pull requests targeting **every branch**. Do not add a branch allowlist or restrict this gate to `master`. Manual `workflow_dispatch` remains available.
4. The same all-branch rule applies to source CI (`ci.yml`), full P6 software qualification (`p6-software-vulkan-acceptance.yml`), full-checkpoint acceptance (`native-olmo3-checkpoint-acceptance.yml`), and the no-Vulkan fail-closed regression (`real-cpu-fallback-chat.yml`). Each workflow MUST keep unrestricted `push` and `pull_request` triggers. Avoid branch allowlists and path filters that could silently skip a commit.
5. This policy applies to all active and future development branches. A branch must contain the workflow definitions (for example, by merging or rebasing the updated `master`) for GitHub Actions to discover and run them there. The tested source is the exact commit from that branch's push or pull request. A branch created from an old base does not inherit future workflow edits until those edits are merged or rebased into it.
6. Workflow execution and merge enforcement are separate: all-branch triggers start the checks, but requiring successful checks before merge also needs repository branch protection/rulesets configured by an administrator. Do not claim merge blocking is enabled unless that configuration is verified.
7. The canonical acceptance is additive to unit, static, shader, parity, packaging, and frontend tests. Those tests MUST NOT be described as a replacement for the real software-Vulkan chat acceptance.
8. A software-Vulkan pass qualifies the software Vulkan path only. It MUST NOT be reported as physical AMD/NVIDIA/Intel GPU qualification or hardware performance qualification.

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


## 7. Complete source-to-working validation ladder

Every source change is expected to pass the applicable lower-level checks and the end-to-end gates. The CI workflows are deliberately complementary; a green unit-test job does not prove that the installed product can run a real model.

| Layer | What is checked | Required evidence / failure condition |
|---|---|---|
| Source integrity | Python compilation, shell syntax, repository scripts, documentation language synchronization | Compile/syntax or synchronization error fails CI. |
| Static quality | Ruff lint on the maintained critical paths and tests | Lint errors fail CI. Extend lint coverage when new critical modules are added. |
| Unit/regression | Full pytest suite across storage, model import, tensor/device graph, tokenizer, CLI, web UI, orchestration, attachments, memory, and installers | Any failing test fails CI. |
| Independent numerical reference | Compare supported graph outputs against trusted reference implementations/checkpoints | Reference tests may use CPU as an independent correctness oracle only. They MUST NOT be used as the product's inference backend or as evidence of a CPU production fallback. |
| Vulkan kernel smoke | Compile and dispatch real Vulkan kernels (including supported matmul/matvec and quantized paths) using Mesa software Vulkan | Missing Vulkan adapter, shader compilation error, or dispatch failure fails the job. |
| Vulkan policy / fail-closed | Hide all Vulkan ICDs and prove required-Vulkan inference exits with the expected diagnostic | Any successful inference without Vulkan, or any CPU arithmetic fallback, fails the job. |
| Full checkpoint integrity | Download pinned source checkpoint, import tensors/assets into isolated SQLite, verify database integrity, tensor inventory, tokenizer assets and upstream hashes | Any mismatch, missing tensor/asset, or integrity error fails acceptance. |
| Full-checkpoint P6 | Execute full-checkpoint parity/generation and transfer/cache measurements on Mesa software Vulkan | Required Vulkan generation, parity, or evidence failure fails the qualification. |
| Native inference | Run the real OLMo 3 model with `--backend vulkan`, capture response and runtime profile | Missing/invalid structured response or insufficient visible output fails. |
| Native service | Start SIFO's own HTTP/Web Chat service using the imported SQLite model and Vulkan | Service must become ready and report a valid status response. |
| Real browser | Playwright/Chromium sends a request and displays the real native model output | Mock, canned, empty, or missing answer fails. |
| Knowledge Memory | Capture real Wikipedia article, explicitly save/review, retrieve reviewed memory, and produce a native answer | Each transition and the final answer must be verified; missing timing/evidence is incomplete. |
| Installer / package smoke | Validate installer safety preflight, shell scripts, build/package metadata and install/restart smoke tests | Broken install, missing dependencies, or inability to start/stop service fails the relevant gate. |
| Evidence / reproducibility | Preserve logs, JSON profiles, test summaries, artifact links, exact commit and run URL | Missing evidence is reported as incomplete, never silently treated as pass. |

### Workflow responsibilities

- **`ci.yml` — source and regression baseline:** compile/lint/shell checks, installer preflight, documentation sync, Python regression tests, independent OLMo reference parity, actual Vulkan kernel smoke, and browser frontend E2E. It MUST run on every branch and pull request.
- **`real-vulkan-chat.yml` — canonical real product path:** Mesa software Vulkan provisioning, pinned OLMo 3 import, native Vulkan inference, SIFO service, real Chromium answer, Wikipedia/Ayumi and Knowledge Memory flow, and timing artifacts. It MUST run on every branch and pull request.
- **`p6-software-vulkan-acceptance.yml` — deep software backend qualification:** full checkpoint integrity, P6 generation/parity, transfer profiling, cache-budget sweep and Vulkan lifecycle/fail-closed regression. It MUST run on every branch and pull request.
- **`native-olmo3-checkpoint-acceptance.yml` — full checkpoint acceptance:** pinned checkpoint import and integrity plus independent reference parity, followed by actual Vulkan generation. CPU is permitted only inside the independent reference comparison, never for the product generation step.
- **`real-cpu-fallback-chat.yml` — negative-path policy test:** despite the legacy filename, this workflow MUST NOT perform CPU inference. It deliberately removes Vulkan ICD visibility and verifies that inference stops with the mandatory-Vulkan diagnostic. It MUST run on every branch and pull request.
- **`build-sifo-bundle.yml` is retired:** it is not a passing substitute for source, Vulkan, or runtime acceptance.

### Source-change expectations

1. A change to `src/sifo/runtime/**`, Vulkan shaders, device tensors, memory budgets, or backend selection requires the full source CI, Vulkan kernel smoke, P6 qualification, fail-closed test, and canonical real-chat acceptance.
2. A change to model import, tokenizer, SQLite model storage, checkpoint manifests, or tensor verification requires unit/regression tests plus full-checkpoint import/integrity, P6 qualification, and canonical real-chat acceptance.
3. A change to CLI, native server, HTTP/API, Web Chat, streaming, browser UI, or conversation isolation requires source CI, browser E2E, and canonical real-chat browser acceptance.
4. A change to Wikipedia acquisition, Knowledge Memory, review/approval, retrieval, or answer grounding requires relevant unit tests and the full real Wikipedia/Knowledge Memory browser acceptance.
5. A change to installer, launcher, packaging, shell scripts, or dependencies requires shell/compile/static checks and installer/package smoke tests; if it affects runtime setup or backend selection, the Vulkan acceptance gates are also mandatory.
6. A documentation-only change still runs all-branch CI triggers. It does not excuse a workflow from validating its YAML or documentation synchronization.

### Branch and pull-request operating procedure

1. Create or update a feature branch from a current base containing the required workflow files.
2. Commit source and tests together. Do not weaken or skip assertions merely to obtain a green result.
3. Push the branch. All-branch workflows should start automatically for that exact commit.
4. Open or update a pull request. Pull-request workflows should validate the merge candidate.
5. Inspect every required workflow, job, step, and artifact. A queued or in-progress job is not a pass.
6. Fix the source/test failure on the same branch, push a new commit, and wait for the new runs to finish.
7. Merge only after all required checks are successful and the branch-protection/ruleset policy (if configured) is satisfied.
8. Re-run acceptance on the final merged commit on the target branch; do not assume a feature-branch pass proves a different merge commit without checking the resulting run.

### Final status vocabulary

- **PASS:** every required check for the relevant source change completed successfully and required evidence is available.
- **FAIL:** at least one required test or policy assertion failed.
- **IN PROGRESS:** one or more required jobs are queued or running.
- **INCOMPLETE:** a required workflow did not run, was skipped/cancelled, required artifacts are absent, or the evidence is insufficient.
- **NOT APPLICABLE:** allowed only with a written reason tied to the change scope; it must not be used to bypass the canonical Vulkan runtime gate for runtime-affecting changes.

A green check on one workflow is not a project-wide pass. Report each workflow separately and identify the exact commit SHA being evaluated.
