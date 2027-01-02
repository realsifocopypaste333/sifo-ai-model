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
- `tests/webchat_browser_e2e.py` — deterministic Playwright Chromium coverage for streaming, conversation isolation, direct-search status, fast-stream completion, unacknowledged-startup timeout, and WikiPro TOC rendering/repair.
- `tests/real_native_webchat_acceptance.py` — separate real native Vulkan inference through Chromium, including service lifecycle/restart/reload coverage.
- `tests/test_webchat_ui.py` — supporting UI contract tests for the right-aligned responsive TOC wrapper and Unicode/duplicate heading IDs.
- `.github/workflows/ci.yml` — installs Playwright Chromium, lints the browser test, and runs `python -m pytest -q tests/webchat_browser_e2e.py`.
- `.github/workflows/real-vulkan-chat.yml` — real native OLMo 3/Vulkan-to-Chromium acceptance.

### WikiPro browser regression scope

The fixture regression `test_chromium_builds_unicode_wikipro_toc_without_mutating_conversation_context` launches Playwright Chromium against a deterministic HTTP fixture serving the production `WEB_CHAT_HTML`. It checks every H2 TOC link, Unicode NFKC/lowercase anchors, duplicate-heading suffixes, Japanese and mixed-script headings, punctuation removal, full-width Latin normalization, fenced-code exclusion, desktop right-float, mobile full-width layout at 390 px, link-to-heading resolution, unchanged raw Markdown in localStorage, and absence of page errors.

The companion `test_chromium_preserves_valid_wikipro_nav_repairs_broken_nav_and_skips_generic_answers` checks that valid navigation is preserved, malformed/incomplete WikiPro navigation is repaired for display, and generic/non-article responses are not forced into WikiPro layout. Deterministic fixtures make renderer behavior reproducible.

**Scope limitation:** these WikiPro browser tests launch Chromium and exercise the production Web Chat HTML/JavaScript, but use a fixture HTTP server and canned Markdown responses. They are browser-rendering regressions, not a launch of the full production SIFO server, not a real OLMo 3 inference test, and not Vulkan hardware qualification. Use the separate native acceptance suite for those claims. A passing fixture regression must be reported with that limited scope.

These are reference tests for the current change, not permission to omit equivalent real-browser coverage from future browser-facing features.

### Verified master CI run — #2693

The following record is tied to the exact master commit and must not be generalized to other commits or workflows:

- **Repository:** `realsifocopypaste333/sifo-ai-model`
- **Branch / commit:** `master` / `34a3b59820ab2789fb587f1ce599e5e108064054`
- **Workflow run:** [SIFO checks #2693](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/53303296063)
- **Result:** 4 jobs completed successfully: Python, OLMo 3 reference parity, Vulkan runtime smoke, and Chromium Web Chat frontend E2E.

**What this run proves—and does not prove:**

- The Python job completed the repository test suite and its listed validation/lint steps.
- OLMo 3 reference parity compares the native CPU graph with the Transformers reference; it is not a real-model Web Chat acceptance run.
- The Vulkan smoke job installs Mesa Vulkan software drivers and explicitly permits software execution. It proves the tested Vulkan shader/dispatch path ran on that CI backend; it does **not** qualify a physical AMD GPU or establish hardware acceleration.
- `tests/webchat_browser_e2e.py` launches Chromium and exercises the production `WEB_CHAT_HTML` against a deterministic fixture HTTP server with canned responses. It is a real browser-rendering regression, but it does **not** launch the full SIFO server or perform real OLMo inference.
- The separate `.github/workflows/real-vulkan-chat.yml` performs real OLMo 3 Vulkan inference and a Chromium Web Chat acceptance. Its automatic push and pull-request triggers are scoped to `sifo-ai-native-004`; it can also be started with `workflow_dispatch`. It is **not** part of master CI run #2693 and is not automatically triggered by a push or pull request targeting `master`.

Therefore, report #2693 as **4/4 CI jobs passed**, with the scopes above. Do not describe it as proof of full production Web Chat + real-model acceptance or physical-GPU qualification. Check the dedicated workflow's own run and artifacts before making those claims.

## 9. Mandatory local Chromium verification before every handoff

This is a hard requirement for every SIFO AI Model change, not an optional CI substitute:

1. After the implementation is complete, launch the Chromium executable available in the working environment directly (prefer Playwright Chromium) and test the final checked-out commit. Do this at the end of the work, after the last code edit.
2. For browser-visible changes, start the actual SIFO application/server and exercise the changed flow through its real HTTP origin and rendered UI. Verify both the expected success path and the failure/timeout path, plus relevant state transitions and persistence. A synthetic fixture may be used for isolated edge cases, but it does not count as a full application E2E test.
3. Record the exact repository, branch, commit SHA, Chromium version, Playwright version, command, application URL, and per-test PASS/FAIL/BLOCKED/SKIPPED result in the relevant test report or pull-request documentation.
4. Preserve a screenshot and browser/server logs for meaningful UI regressions. The report must link or identify the exact artifacts and explain what they prove.
5. Run this verification after the final edit. If code changes after the browser run, rerun the relevant Chromium tests on the new commit.
6. Do not say “tested in Chromium” unless the browser process actually launched and the assertions ran. Do not describe a fixture-only test as testing the full SIFO application. Do not claim access to the user's desktop browser. Firefox and other browsers must be reported separately and only when actually tested.
7. If the local application, model, or runtime is unavailable, mark the full E2E as BLOCKED and explain the missing dependency. Never replace missing runtime evidence with a fake PASS. CI status must also be checked on the exact final commit before merge.

The final response for each completed change MUST include a compact verification record: browser/version, tested commit, exact test scope, number of passed/failed tests, and any unrun or blocked checks. A successful unit or source-contract test alone is not a browser verification.

## 10. Local Chromium verification record — PR #39 runtime-ACK visibility fix

**Date:** 2027-01-01  
**Branch under test:** `fix/render-respects-runtime-ack`  
**Commit under test:** `6da2d45ee9f0572a69ae2831183f8e2a1e22db7d`  
**Browser:** Chromium `144.0.7559.96` (headless, launched from `/usr/bin/chromium`)  
**Driver:** Playwright Python installed in the working environment  
**Result:** 5 passed, 0 failed.

The local browser regression harness exercised the same render visibility guard and completion cleanup added for PR #39. It covered: native request hidden without runtime ACK after render; acknowledged runtime displays the generating phase; failed unacknowledged request clears panel identity and remains hidden; direct search remains visible; switching conversations keeps the inactive panel hidden.

**Scope limitation:** this was a focused Chromium regression harness using the production visibility conditions, not a launch of the full SIFO server or a real model inference. Therefore it is evidence for the UI visibility logic only; it is NOT a full Web Chat application E2E, native inference acceptance, Vulkan qualification, or the GitHub CI result. The corresponding full browser and native checks remain governed by the CI/acceptance requirements above.

## 11. PR #39 — runtime acknowledgement visibility regression record

**Repository:** `realsifocopypaste333/sifo-ai-model`  
**Target branch:** `sifo-ai-native-004`  
**Source branch:** `fix/render-respects-runtime-ack`  
**Pull request:** [#39](https://github.com/realsifocopypaste333/sifo-ai-model/pull/39)  
**Merge commit:** `4b8efb44350efe1f494f5f5a379bdbe100e395a3`  
**Merge status:** MERGED (2027-01-01).

The merged change fixes the render-level visibility guard for the native activity panel. While a native request is busy but runtime acknowledgement has not arrived, rendering must not reveal the `Starting AI` panel again. Acknowledged native activity can become visible for the active conversation. Direct-search activity remains independent because it follows its own provider lifecycle. Completion cleanup clears the panel identity and hides the panel.

The PR includes UI contract assertions and Chromium browser regression coverage for unacknowledged startup after render, acknowledged activity, failed unacknowledged requests, direct-search visibility, conversation switching, and the fast-stream/status-poll race. The PR's local verification record reports **5 passed, 0 failed** using Chromium 144.0.7559.96 and Playwright Python on commit `6da2d45ee9f0572a69ae2831183f8e2a1e22db7d`.

**Evidence boundary:** this local record is a focused Chromium regression harness using production visibility conditions. It is not evidence that the full SIFO server was launched, that real model inference was exercised, or that physical-GPU/Vulkan backend qualification passed. The PR discussion also documented infrastructure rate limiting (HTTP 429) in one no-Vulkan workflow before its fail-closed assertion. Do not convert that failure into a product PASS. Consult the exact GitHub Actions run and artifacts for any claim about CI status.

The merge establishes that PR #39's code changes are in the target branch at the merge commit. It does not waive the separate full-application browser E2E, native inference, Vulkan software/physical qualification, or performance gates defined above.
