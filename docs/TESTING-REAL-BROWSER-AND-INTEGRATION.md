# Real Browser and Integration Testing Standard

**Status: REQUIRED**  
**Applies to:** all browser-facing SIFO features, Web Chat, HTTP/API integration, and native-inference acceptance tests.

This document defines the minimum evidence required before a test may be reported as passing. A mock, fake executor, source-string assertion, or JavaScript-only simulation is not a substitute for exercising the real application in a real browser.

## 1. Mandatory real-browser requirement

Every browser-facing feature MUST have an end-to-end test that launches **Playwright Chromium** and drives the actual application through its user-visible interface.

Where applicable, the test MUST:
- Launch real Chromium through Playwright, not a DOM emulator or mocked browser.
- Start the actual SIFO application/server and navigate Chromium to its real HTTP origin.
- Interact through the rendered UI: fill controls, click/submit, navigate, and observe visible output.
- Assert user-visible behavior and meaningful state changes, not only source strings or internal helper calls.
- Verify loading, success, error, cancellation, and relevant race/concurrency behavior.
- Verify persistence by reload or the application's actual persistence layer (for Web Chat, verify the completed conversation in localStorage).
- Clean up browser contexts, browsers, servers, and child processes even when a test fails.
- Capture actionable logs and artifacts on failure.

A test that imports Playwright but skips Chromium, mocks the browser, or never drives the real UI does NOT satisfy this requirement.

## 2. Test layers are complementary, never interchangeable

| Layer | What it proves | Required approach |
| --- | --- | --- |
| Unit | An isolated function/rule behaves correctly | Fast isolated tests; mocks/fakes allowed |
| Component/UI | UI logic and rendering | Real DOM/browser coverage where browser behavior matters |
| Browser E2E | A user can complete the flow | Playwright + real Chromium + running application |
| Service/API integration | Components communicate over actual interfaces | Start the real service and make HTTP/API requests |
| Native inference acceptance | Native runtime produces a model response | Real SIFO native inference with the selected real model |
| Backend qualification | The declared backend executes the workload | Run on the declared backend/device; report software fallback separately |

Mocks and fake executors remain useful for deterministic unit tests and controlled edge cases. They may supplement, but must never be reported as proof of real service integration, real model inference, or hardware/backend qualification.

## 3. SIFO Web Chat streaming acceptance

The Web Chat browser acceptance test MUST verify the complete user-visible lifecycle:

1. Chromium opens the running SIFO Web Chat application.
2. A user submits a prompt through the visible composer.
3. The assistant bubble appears before the first response token arrives.
4. A waiting/typing state is visible while no token has arrived.
5. Text appears incrementally as actual stream chunks arrive.
6. The completed answer becomes a normal, non-streaming assistant message.
7. The final answer is saved to the correct conversation and passes the persistence check.
8. Switching conversations during an active response does not place text in the wrong conversation.
9. Errors and aborted requests leave the UI consistent and recoverable.

Use deterministic delayed executors for timing/race assertions, but ALSO keep a separate real-native-inference browser acceptance test. Passing the delayed fake-executor test alone is not sufficient.

## 4. Real native inference through Chromium

Native inference acceptance MUST cover the actual end-to-end path:

Playwright Chromium → SIFO Web Chat → native SIFO HTTP server → Ollama-compatible API → SIFO native inference → selected model/backend

The test MUST:
- Start the native SIFO server using the intended model database/checkpoint.
- Select and explicitly report the backend (for example, Vulkan or CPU).
- Check server readiness and backend identity before sending the prompt.
- Submit the prompt from Chromium through the Web Chat UI, not by substituting a direct inference API call.
- Assert that a non-empty model-generated answer becomes visible in the assistant bubble.
- Assert that streaming completes and the answer is persisted.
- Fail on server startup errors, unavailable model, wrong backend, empty/invalid answer, timeout, or browser errors.
- Preserve server logs, backend/runtime status, model identity, test output, and relevant profiles as CI artifacts.

A skipped native test is NOT passed. CPU fallback is NOT Vulkan qualification. If the intended GPU/backend is unavailable, report BLOCKED or NOT QUALIFIED; never silently relabel fallback as success.

## 5. CI requirements

CI workflows for browser-facing changes MUST:
- Install Playwright and install Chromium explicitly (for example: python -m playwright install --with-deps chromium).
- Run the real Chromium test on the commit under test.
- Avoid checking out a different branch or stale base revision for acceptance.
- Start and health-check the actual service before browser execution.
- Use bounded startup/test timeouts and print server logs on failure.
- Stop services in an always() cleanup step.
- Upload test reports, browser diagnostics where available, server logs, backend/model status, and inference artifacts even after failure.
- Make required acceptance checks visible as required CI statuses before merge.

## 6. Evidence and reporting

Every acceptance report MUST identify:
- Repository, branch, commit SHA, workflow/run URL, and test command.
- Browser name/version and Playwright version.
- Application/server URL and service readiness result.
- Model identifier and model source/database/checkpoint.
- Backend/device actually used; distinguish hardware execution from software fallback.
- Test names and exact pass/fail/skip status.
- Relevant logs/artifacts and failure details.
- Whether the answer was visibly streamed and persisted.

Use only these status meanings:
- **PASS:** the required real test executed and every assertion passed.
- **FAIL:** the test executed and an assertion or runtime step failed.
- **BLOCKED:** the test could not run because a required dependency, device, model, or service was unavailable.
- **SKIPPED:** the test did not execute. This is never equivalent to PASS.

Never claim a workflow, native inference, Vulkan execution, browser rendering, or persistence passed based only on a queued/pending run, fake executor, unit test, or successful server health check.

## 7. Merge gate

For changes affecting browser-visible behavior, merge is BLOCKED until the required real Chromium E2E test passes on the exact PR head commit. For native inference/backend claims, the corresponding real-model/backend acceptance test MUST also pass on that exact commit.

Keep the base branch unchanged. Develop and validate on the feature branch. Do not merge while required checks are pending, queued, skipped, blocked, or failing.

## 8. Current Web Chat reference tests

The current Web Chat work uses:
- tests/test_webchat_browser.py — Playwright Chromium delayed-executor streaming test and real native-inference browser test.
- tests/test_webchat_ui.py — supporting UI regression coverage.
- .github/workflows/ci.yml — standard CI and browser test setup.
- .github/workflows/real-vulkan-chat.yml — real native OLMo 3/Vulkan-to-Chromium acceptance.

These are reference tests for the current change, not permission to omit equivalent real-browser coverage from future browser-facing features.
