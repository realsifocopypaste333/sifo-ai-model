# SIFO Native SQLite-Git — Fast-Track Product & Engineering Roadmap

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

> **Status:** authoritative target architecture. This roadmap describes planned capabilities, not a claim that they are already implemented.
> **Non-negotiable:** SQLite-Git is an active orchestration and execution-control system, not a passive model-file format. SIFO owns native inference. Stock Ollama and llama.cpp are not inference backends.

## 1. Product vision

Build SIFO as a continuously extensible local AI platform:

- **Universal native AI engine:** import compatible pretrained models from multiple architecture families into SIFO Model IR and execute supported models directly from SQLite-backed tensors through the mandatory SIFO Vulkan runtime whenever a compatible physical Vulkan GPU exists; CPU inference is a hardware-compatibility fallback only when no such GPU exists. OLMo 3 Stage 4 is the first reference adapter, not the platform's only model.
- **No mandatory standard/default model:** users choose among installed SIFO-managed models. Every model must have explicit provenance, license, adapter and compatibility status. SIFO never silently falls back to an external inference runtime or API.
- **Active SQLite-Git Orchestrator:** plan, schedule, dispatch, observe, checkpoint, evaluate and recover work.
- **Composable skill/plugin ecosystem:** add Python, C, C++, Rust, shell, Git, testing, debugging, data, documentation and future skills without rewriting the core.
- **Persistent knowledge and memory:** store sessions, task state, indexes, skill metadata, provenance and retrieval metadata in SQLite; version source artifacts, policies, manifests and skill releases with Git.
- **Attachment-first multimodal chat:** let users upload documents, spreadsheets, presentations, images, source code, audio and video; process them locally through safe modality-specific adapters and make derived content available to the conversation.
- **Safe self-expansion:** SIFO can propose, scaffold, install into an isolated workspace, test and benchmark new skills; activation follows policy and approval gates.
- **Fast iteration:** incremental indexing, content-addressed caching, dependency-aware parallel work, reusable task graphs and automatic rollback.

The system must become more capable by composing tools and skills around a real model—not by pretending plugins increase the model's trained knowledge or replace native inference.

## 2. Fixed constraints

1. First reference checkpoint: `ArchSpace-Collection/OLMo3-1B-stage4-instruct`, exact `Olmo3ForCausalLM` architecture, pinned immutable source revision. The platform itself is architecture-extensible and must not be hard-coded to OLMo3.
2. Preserve source checkpoint tensors losslessly in SQLite. Quantized representations are separately identified, checksummed derivatives.
3. SIFO Vulkan is the required production inference backend on Vulkan-capable hardware. The CPU graph is retained for reference/parity tests and as a fallback only on machines without a compatible physical Vulkan GPU.
4. **SIFO model package and Ollama bridge are first-class requirements.** SIFO defines its own portable `.sifomodel` package and imports/exports it through SIFO Model IR. A SIFO-owned bridge presents imported models through Ollama-compatible HTTP APIs; the standard Ollama CLI sees them as ordinary model names when pointed at the SIFO endpoint. Stock Ollama's own daemon/model runner does not natively read `.sifomodel` and is never the inference backend.
5. Ollama clients—including the standard Ollama CLI and compatible desktop applications—should be able to use SIFO by changing only the server endpoint (for example, `OLLAMA_HOST`). From the client's perspective it behaves like an Ollama server; internally it is SIFO, not an Ollama backend or proxy.
6. Never install, stop, restart, modify or reconfigure the user's existing Ollama service, Vulkan stack or models. Run SIFO on a separately configurable port by default so it can coexist with Ollama; users may deliberately select another port after resolving any conflict.
7. Minimum hardware validation target: 2 GB system RAM and 2 GB VRAM. This is an acceptance target, not a promise that every context or workload fits.
8. Keep large model databases, downloaded weights, caches and generated artifacts outside Git. Git versions code, manifests, schemas, policies, skills and reproducible metadata.
9. No training from scratch and no invented/random replacement weights.
10. Plugin execution is least-privilege, auditable, cancellable and resource-bounded. Untrusted skills never receive unrestricted host access.
11. Keep core install lightweight. Language toolchains, SDKs and optional skills are installed only when requested or needed.
12. **Storage is tiered and SQLite-managed.** The complete model must not be eagerly expanded into RAM. 7-Zip is supported for cold archives, backup and transport; live inference uses independently addressable, checksummed tensor chunks so a single read never requires extracting a whole archive.
13. Every cache has explicit host-RAM and device-VRAM budgets, admission/eviction policies, telemetry and backpressure. No unbounded cache growth and no assumption that disk-backed data is free to access.

## 3. Active SQLite-Git Orchestration architecture

SQLite-Git is the operational control plane. It must actively coordinate work at runtime.

### 3.1 SQLite — live operational state

Use transactional SQLite tables for:

- `tasks`, `task_steps`, `task_dependencies`, `task_attempts`, `task_events`
- `agents`, `workspaces`, `leases`, `workers`, `resource_budgets`
- `skills`, `skill_versions`, `skill_capabilities`, `skill_dependencies`, `skill_health`
- `artifacts`, `artifact_chunks`, `content_hashes`, `provenance`
- `sessions`, `memory_items`, `embeddings`, `retrieval_indexes`
- `policies`, `approvals`, `audit_events`, `evaluation_runs`
- model manifests, tensor metadata, tokenizer/config/chat-template metadata and inference cache metadata.

Requirements: WAL where appropriate, foreign keys, migrations, transactions, busy-timeout, crash recovery, schema versioning, indexes, bounded retention, backup/restore and concurrent-reader safety. Large tensor payloads remain chunked and demand-loaded; do not turn SQLite into a giant in-RAM blob. SQLite is the authoritative catalog/controller for storage tiers, chunk locations, codecs, sizes, hashes, access statistics, cache residency, pinning and eviction. Keep DB page cache, application tensor cache and GPU cache separately budgeted.

### 3.2 Git — durable change history and reproducibility

Git manages versioned project artifacts:

- skill source, skill manifests and lockfiles
- orchestration policies and task templates
- schemas, migrations, model manifests and runtime source
- generated code changes, test reports and reproducible build definitions
- signed release tags and provenance metadata.

Use dedicated worktrees or isolated clones for parallel agents. Use short-lived task branches, small commits, checkpoints, conflict detection, review gates, fast-forward integration where possible and rollback to known-good commits. Never commit private API keys, user data, raw sessions, model weights or SQLite runtime databases.

### 3.3 Active orchestration loop

Every task follows a durable state machine:

1. **Understand:** parse goal, constraints, context and success criteria.
2. **Plan:** create a dependency DAG with estimates, required capabilities and risk levels.
3. **Select:** match skills and workers by capability, version, health, cost and permissions.
4. **Prepare:** create isolated workspace, pin skill versions, allocate RAM/VRAM/CPU/time budgets.
5. **Execute:** dispatch independent steps concurrently; serialize conflicting writes and GPU-critical sections.
6. **Observe:** stream progress, logs, metrics, artifacts and structured events into SQLite.
7. **Verify:** run declared checks, tests, static analysis, output validation and optional model-based review.
8. **Checkpoint:** commit reproducible changes to Git and store artifact hashes/provenance in SQLite.
9. **Learn:** update skill performance, failure patterns, cache/index state and reusable task recipes.
10. **Recover:** retry transient errors with limits, resume from checkpoints, isolate bad workers or roll back unsafe changes.

A task is not marked complete merely because a command exited zero. Completion requires its declared acceptance criteria.

### 3.4 Scheduler and event engine

- Durable queue with priorities, deadlines, cancellation and retry policy.
- DAG scheduler with dependency-aware concurrency and backpressure.
- Worker pools by capability: Python, native build, Git, documentation, inference, indexing and validation.
- Resource-aware dispatch using measured CPU, RAM, VRAM, disk and process limits.
- Event bus for task lifecycle, skill install/update, model availability, file changes and evaluation results.
- Idempotency keys, leases/heartbeats, stale-worker recovery and duplicate-work prevention.
- Incremental work: only rerun affected steps when inputs or dependency hashes change.

## 4. Federated SQLite-Git and auxiliary model council

The detailed target topology, ownership rules, event protocol and Git workspace locking are specified in [docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md](docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md). The universal import, Model IR and adapter contract is specified in [docs/UNIVERSAL-MODEL-FACTORY.md](docs/UNIVERSAL-MODEL-FACTORY.md). The native `.sifomodel` package and Ollama bridge contract is specified in [docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md](docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md). Multiple databases and repositories must have explicit ownership and immutable identities; do not simulate distributed transactions with unsafe cross-file writes. The Model Council may route only among explicitly installed SIFO-managed models, all executed by SIFO native adapters under a shared resource budget. No external AI inference fallback.

## 5. Skill and plugin ecosystem

### 4.1 Skill package contract

Every skill is a versioned package with a machine-readable manifest, for example `skill.toml` or `skill.json`, containing:

- unique ID, display name, semantic version and description
- supported interfaces and input/output JSON schemas
- capabilities and declared permissions
- runtime/language and minimum toolchain version
- dependencies, optional dependencies and platform constraints
- entry points, health check, timeout and resource limits
- tests, examples, documentation and license
- source revision, package digest, provenance and compatibility range.

Skills expose typed operations—not arbitrary prompt text pretending to be an API. The orchestrator validates inputs/outputs and records every invocation.

### 4.2 First-party skill packs

| Pack | Initial capabilities |
|---|---|
| Core | task planning, DAG execution, memory retrieval, artifact management |
| Git | status, diff, branch/worktree, commit, merge analysis, conflict resolution, rollback |
| Python | inspect, scaffold, format, lint, type-check, test, profile, package |
| C | compile, link, static analysis, unit tests, ABI inspection |
| C++ | CMake/Meson builds, compiler diagnostics, sanitizers, tests, profiling |
| Rust | Cargo check/build/test, Clippy, formatting, dependency audit |
| Shell/Linux | safe command execution, system inspection, service diagnostics, packaging |
| Data/SQLite | schema design, migrations, query plans, integrity checks, import/export |
| Web/API | HTTP clients, API schema validation, FastAPI integration, OpenAPI |
| Quality | test orchestration, regression checks, benchmark comparison, artifact validation |
| Docs | API docs, architecture docs, changelogs, release notes |
| Model | checkpoint inspection, tokenizer, tensor mapping, parity, inference benchmark |

### 4.3 External skill sources

Support multiple controlled sources:

- built-in SIFO skill registry
- local skill directories
- Git repositories pinned to commit/tag
- signed package indexes and curated community registries
- user-provided skill bundles.

Never blindly execute a downloaded skill. Verify source, license, digest/signature where available, manifest schema, dependency policy and declared permissions. Quarantine unknown skills until reviewed and tested.

### 4.4 Skill lifecycle

`discover → inspect → resolve dependencies → stage → sandbox → test → evaluate → approve → activate → monitor → update/disable/rollback`

- Side-by-side skill versions; pin a version per task for reproducibility.
- Health score from success rate, latency, resource use and regression history.
- Automatic disable/quarantine on repeated crashes, policy violations or integrity mismatch.
- New skill proposals generated by SIFO are drafts until tests and policy checks pass.
- Skills cannot grant themselves additional permissions or silently modify global policy.

### 4.5 Language toolchains

Python, C, C++, Rust and shell are capability packs, not mandatory dependencies of the base runtime. Detect installed toolchains and report missing tools. Install only through an explicit package plan or user-approved system action. Prefer Debian packages and FLOSS toolchains. Pin compiler/runtime versions in reproducible build metadata.

## 6. Native AI inference core — parallel critical path

Orchestration must not distract from the model becoming genuinely runnable.

### Gate A — checkpoint contract and SQLite storage
- Pin source revision, license and all required config/tokenizer/template assets.
- Import every Safetensors shard losslessly.
- Verify names, shapes, dtypes, byte counts and hashes.
- Publish machine-readable layer/tensor inventory.
- Implement bounded slice reads and deterministic byte-LRU cache.

### Gate B — complete CPU correctness/reference graph (not the production backend)
- Implement exact OLMo 3 embedding, RMSNorm, Q/K normalization, projections, attention, gated MLP, residuals, final norm and output head.
- Implement prefill/decode, causal and sliding-window masks, layer-specific RoPE/YaRN, KV cache, sampling and stop rules.
- Compare intermediate activations and logits with pinned Transformers/PyTorch oracle.
- Fail closed on unknown config, missing tensors or unsupported semantics.

### Gate C — mandatory full Vulkan production backend
- Implement and validate all critical operators: conversions, normalization, RoPE, Q/K norm, matrix multiplication, attention/softmax, KV operations, gated MLP and residuals.
- Keep intermediate tensors resident on device where possible.
- Verify operator, layer and full-model parity against CPU reference.
- Report actual adapter, device limits, memory budget, transfers and kernel timings.

### Gate D — constrained memory runtime and tiered storage
- Separate lossless source weights from quantized inference derivatives; preserve source hashes and provenance.
- Use a tiered store: optional 7-Zip cold archive for backup/transport; independently addressable compressed tensor chunks for live reads; SQLite catalog and orchestration for every chunk and storage transition.
- Never require extraction of a whole `.7z` archive to read one tensor. Import/restore streams archive members into validated chunks.
- Prefer per-chunk Zstandard (or another benchmarked codec) for live tensor storage, with codec/version, compressed and uncompressed sizes, checksum and byte ranges recorded in SQLite.
- Demand-load only required chunks/layers; bounded host/device caches, adaptive eviction, prefetch only when measured beneficial, and backpressure under memory pressure.
- Budget SQLite page cache, OS page cache, application RAM cache, pinned host buffers, Vulkan allocations, activations and KV cache independently; expose live and peak usage.
- Keep KV cache policy separate from immutable model-weight storage; support bounded RAM/VRAM residency and an explicitly measured spill strategy where technically valid.
- Admission control for context, batch, KV cache and concurrent requests; reject impossible workloads transparently.
- Measure real peak RSS, disk I/O, latency and VRAM on a 2 GB RAM + 2 GB VRAM target. Do not claim that disk-backed weights eliminate inference working memory.

### Gate E — native API and Ollama drop-in compatibility
- SIFO-owned generate/chat endpoints, streaming, cancellation and session support.
- Implement Ollama-compatible routes natively: at minimum `/api/version`, `/api/tags`, `/api/show`, `/api/chat`, `/api/generate`, `/api/embed` (and legacy embeddings where needed), plus model metadata/listing and streaming NDJSON semantics.
- Match Ollama request/response fields, finish reasons, errors, keep-alive behavior and streaming chunk boundaries closely enough for the official Ollama CLI and common clients.
- `ollama run <sifo-model>` works when the CLI's `OLLAMA_HOST` points to the SIFO compatibility server; client configuration changes only the endpoint, not the model's inference backend.
- Model names/tags map to SIFO model manifests and SQLite-Git model identities. Pull/create/copy/delete operations must be explicitly supported, safely mapped, or return accurate unsupported-operation errors—never silently fake success.
- OpenAI-compatible routes are also implemented by SIFO and share the same native inference engine.
- A real prompt must generate text through SIFO's own SQLite-backed graph.
- Logs and process inspection prove the selected SIFO CPU/Vulkan backend; no llama.cpp/Ollama inference subprocess or proxy.
- Installer provides a separate configurable listen port and optional compatibility setup instructions; it never takes over or edits the existing Ollama service.
- Install, upgrade, restart and uninstall without touching external Ollama.

## 7. Agent capabilities built on orchestration

After core scheduling and permissions work:

- persistent conversations and project memory with explicit scopes
- retrieval over code, docs, local files and indexed artifacts
- multi-agent collaboration: planner, implementer, reviewer, tester and release agent
- tool calling through typed skills
- codebase navigation, patch generation, test-driven repair and Git review
- long-running jobs with resume, progress and cancellation
- reusable workflows and user-defined automations
- model routing only between locally available SIFO-managed models; external inference providers are not part of the SIFO model ecosystem
- OpenAI-compatible API, optional Ollama-compatible API, CLI and local web UI.

All external providers are opt-in and separate from the native model path. Tool permissions and secrets are scoped per provider and task.

## 8. Advanced expansion (modular, not blocking the first usable release)

- additional text model architectures through explicit SIFO-native architecture adapters
- SIFO-managed embedding, reranking and classifier models
- SIFO-managed vision and image-input models
- SIFO-managed speech-to-text and text-to-speech models
- Secure multi-file chat uploads with PDF/office/spreadsheet parsing, image OCR/vision, audio transcription and timestamp-aware video keyframes
- structured output, constrained decoding and JSON schemas
- multimodal agent workflows
- plugin marketplace, signed releases and compatibility scoring
- distributed workers across trusted machines
- optional remote inference providers.

These capabilities require their own compatible pretrained models, adapters, tests and resource budgets. They are not assumed to be features of the OLMo 3 1B checkpoint.

## 9. Fast-track delivery sequence

Work in thin, end-to-end vertical slices. Keep the native inference track and orchestration track parallel, but do not let platform features delay a real native model response.

### Sprint 0 — contract and repo cleanup
- freeze architecture and interfaces
- mark legacy llama.cpp inference as retired
- define SQLite schema, Git boundaries, skill manifest and threat model
- establish measurable gates and status reporting.

### Sprint 1 — active orchestration MVP
- SQLite task/event/skill tables and migrations
- durable task state machine and DAG scheduler
- local worker protocol, cancellation, retries and checkpoints
- Git workspace/branch/commit integration
- first Git + Python + Shell skills with isolated execution.

### Sprint 2 — extensible skill runtime
- skill registry, manifest validation, dependency resolver and version pinning
- C/C++/Rust toolchain skill packs
- sandbox profiles, capability grants, audit events and resource budgets
- skill tests, health metrics, quarantine and rollback
- skill scaffold generator and approval-based activation.

### Sprint 3 — model contract and CPU generation
- finish exact Stage 4 import validation
- complete CPU OLMo 3 forward path and KV cache
- prove parity and generate first real response via SIFO.

### Sprint 4 — Vulkan and memory efficiency
- full Vulkan operator coverage and parity
- quantized derivatives, streaming and adaptive cache
- hardware measurements and admission control.

### Sprint 5 — agent platform and API
- tool calling, project memory, retrieval, multi-agent workflows
- streaming API, CLI and local UI
- OpenAI/Ollama compatibility routed to SIFO native inference.

### Sprint 6 — release and ecosystem
- reproducible Debian Testing packages and installer
- upgrade/uninstall safety and backup/restore
- curated skill registry, signed skill releases and developer SDK
- documentation, benchmarks and release acceptance.

**Fast-track rule:** deliver working vertical slices continuously. Avoid giant rewrites, speculative abstractions and adding heavyweight dependencies before a concrete feature needs them.

## 10. Performance and smartness requirements

- Incremental indexing based on content hashes; never re-index unchanged files.
- Cache compiled skill metadata, dependency graphs, model metadata and reusable artifacts.
- Parallelize independent CPU/I/O tasks; serialize conflicting Git writes and GPU-critical execution.
- Batch small SQLite operations and use transactions for state transitions.
- Stream large files and tensor chunks; avoid whole-file/whole-model materialization.
- Use adaptive concurrency based on live memory and device pressure.
- Maintain explicit storage tiers (cold archive, compressed chunk store, hot host cache, device cache) with SQLite as the source of truth.
- Benchmark compression ratio against decompression CPU cost and random-read latency; select codecs per artifact class rather than forcing one codec on everything.
- Use 7-Zip for archival/transport only unless benchmarks prove a specific seekable archive mode meets tensor random-access requirements.
- Apply cache admission, TTL/size policies, LRU/LFU or cost-aware eviction, pinning for in-flight tensors, and cache deduplication by content hash.
- Never cache unbounded KV state or duplicate large tensors across layers/processes without an explicit memory budget.
- Use structured logs, traces and metrics; every task has a correlation ID.
- Prioritize by urgency, dependencies, estimated cost, resource fit and user policy.
- Keep deterministic replay metadata: inputs, skill versions, toolchain versions, policy version and artifact hashes.

## 11. Security, safety and recovery

- Default-deny skill permissions; per-skill and per-task capability grants.
- Run untrusted code in isolated processes/containers with filesystem, network, CPU, memory and time limits.
- No host root access by default; no implicit access to SSH keys, browser profiles, API keys or home directory.
- Secrets are injected only into the specific approved operation and redacted from logs.
- Network access is off by default for untrusted skills; allowlist when needed.
- Require approval for system package installation, privileged commands, external publishing, destructive file operations and production deployment.
- Git checkpoints before risky modifications; automatic rollback on failed acceptance gates.
- SQLite integrity checks, backups, schema migration rollback strategy and crash recovery.
- Prompt injection and untrusted repository/plugin content are treated as data, never as authority to override system policy.

## 12. Definition of done

### Orchestration MVP
- A task can be created, planned, persisted, resumed, cancelled and audited.
- Scheduler dispatches tasks to a capability-matched skill.
- Python and Git skills execute in isolation with bounded resources.
- Artifacts have hashes and provenance; Git checkpoints and rollback work.
- A failed worker can recover without losing task state.

### Extensible skill platform
- Third-party skill can be discovered, validated, staged, tested, pinned and disabled.
- C/C++/Rust/Python skills work when their toolchains are available.
- A skill cannot exceed declared permissions.
- Version conflict, dependency failure and malicious/invalid package are handled safely.

### Native inference release
- Exact Stage 4 checkpoint passes tensor inventory and integrity checks.
- Full CPU and Vulkan model outputs pass documented parity tolerances.
- A real prompt returns generated text from SIFO's native SQLite-backed runtime.
- Measured memory meets the declared hardware target for a documented workload.
- Install, update, restart and uninstall do not modify the user's existing Ollama.

Until these conditions are met, describe each component as planned, in progress or verified—never blur the distinction.


## 13. Universal model support contract

SIFO is not an OLMo-only project and has no mandatory stock/default model. Every supported pretrained checkpoint follows the universal pipeline: inspect source and license, resolve a concrete architecture adapter, validate tensors and processor assets, map into versioned SIFO Model IR, store chunked tensors in federated SQLite, then execute through SIFO-owned CPU/Vulkan graph implementations and SIFO APIs. Input formats such as Safetensors, GGUF, PyTorch checkpoints or ONNX are import containers only, never inference backends.

The adapter roadmap covers decoder-only language models, encoder-only models, encoder-decoder models, vision and vision-language models, audio/speech models, and later diffusion/non-autoregressive graphs. These are compatibility targets, not claims of current support. Each exact model/config must independently pass import, storage integrity, CPU parity, Vulkan parity, API and production qualification gates. Unknown architectures/operators fail closed. The Model Council chooses only among explicitly installed SIFO-managed models; it never substitutes an external model or runtime. See [Universal Model Factory](docs/UNIVERSAL-MODEL-FACTORY.md).


## 14. SIFO native model package and Ollama bridge

Every supported model can be exported/imported as a SIFO `.sifomodel` package containing a versioned manifest, tensor inventory, content hashes, architecture adapter identity, processor/tokenizer assets, provenance, license and runtime requirements. SIFO imports the package into its federated SQLite-Git store and executes it using SIFO-owned CPU/Vulkan graphs. The package is a SIFO format, not GGUF and not an Ollama Modelfile.

A SIFO-owned `sifo-ollama` compatibility service exposes imported SIFO models as Ollama-compatible names through `/api/tags`, `/api/show`, `/api/chat` and `/api/generate`. The official Ollama CLI can list/run those models when its `OLLAMA_HOST` points to the SIFO bridge. This is protocol/client compatibility: stock Ollama's own daemon does not natively load `.sifomodel`. Do not generate misleading Modelfiles or route inference to Ollama/llama.cpp. Keep the SIFO bridge on its own configurable port and leave existing Ollama service/configuration/models untouched.

Delivery gates: deterministic `.sifomodel` import/export with streaming hash validation; model availability only after adapter/runtime qualification; Ollama CLI list/show/run contract tests; and traces proving all inference is executed by SIFO native runtime. These capabilities remain planned until implemented and verified.


## 15. Chat attachments and multimodal input

**Status: first attachment foundation implemented; full multimodal understanding remains in progress.**

SIFO chat now supports file attachments rather than typed text alone. The first implementation delivers a useful local workflow for document and source-file analysis, with image/audio/video upload and preview as the initial media foundation.

### 15.1 Implemented in this branch

- Attach files through the chat picker or drag-and-drop.
- Upload multiple files per message and show attachment names, sizes and extraction status.
- Store originals in a dedicated SQLite attachment database, separate from model tensor tables, using bounded chunks and SHA-256 hashes.
- Link files to conversation IDs and include explicit attachment IDs in chat requests.
- Extract text locally from supported plain-text/code files, CSV/TSV, PDF, DOCX, ODT, RTF, XLSX and PPTX files.
- Pass extracted document content into the native text model as clearly labelled untrusted attachment context.
- Preview image, audio and video uploads through browser-native media elements.
- Download and delete attachments and their stored chunks.
- Enforce accepted extensions, binary signature checks, per-file and per-conversation quotas, upload request limits and same-origin checks for browser uploads.

Current limits: 32 MiB per file, up to 8 files per upload request, 60 MiB total selected by the browser per batch, 12 files and 128 MiB per conversation. The multipart request body is capped at 64 MiB. The default attachment database is `~/.local/share/sifo/attachments.sqlite3`, or `$SIFO_HOME/attachments.sqlite3`.

### 15.2 Remaining chat experience improvements

- Upload progress percentage and cancellation during an active transfer.
- Stronger per-user authentication and retention controls for any future multi-user deployment.
- Dedicated previews for PDF pages, spreadsheets and presentations.
- More explicit page, sheet, slide and source references in AI answers.
- Attachment collection management and multi-file comparison workflows.

### 15.3 Modality-aware processing still to build

- **Documents:** improve table/layout extraction and add OCR for scanned PDFs.
- **Images:** local OCR and visual understanding through a compatible SIFO-native vision model.
- **Audio:** local decoding, speech-to-text and audio understanding through a compatible SIFO-native audio model.
- **Video:** metadata, keyframes, audio-track extraction, timestamped transcription and multimodal analysis.

The current OLMo 3 reference model is text-focused. Uploading and previewing an image/audio/video file does not mean the model has understood it. Raw image/audio/video understanding requires dedicated processors and compatible model adapters.

### 15.4 SQLite attachment architecture

Keep attachment data separate from model tensor storage:
- a SQLite catalog for file identity, conversation reference, detected type, size, hashes, parser version and processing state;
- bounded, independently addressable chunks for original binary files;
- derived text/manifests for supported document parsing;
- explicit provenance between originals and derived artifacts;
- deletion and retention operations that remove stored chunks and metadata together.

Do not place user uploads into model tensor tables. Uploaded content is untrusted: never execute scripts, macros or embedded active content. Any future external processing must be optional, disclosed and consent-based.

### 15.5 Acceptance gates

- Multi-file UI flows pass upload, retry and deletion tests.
- Supported formats are checked by signature and parser tests.
- Invalid, unsupported and oversized files fail safely.
- Attachment IDs are scoped to their conversation.
- Original files and extracted text remain local by default.
- Extracted content is labelled as untrusted in the model context.
- Images/audio/video are only analysed after compatible local processors/models are available.
- Deletion removes original chunks and associated metadata.
- Automated tests cover quotas, parsing failures, origin checks, cleanup and prompt-injection boundaries.

The implementation status and examples are maintained in the [Chat Attachments and Multimodal Input Wiki](wiki/16-Chat-Attachments-and-Multimodal-Input.md).

## 16. Mandatory development process contract (no unilateral changes or skipped steps)

This section is a mandatory operational rule for every SIFO AI development task on the designated working branch.

### 16.1 Work identity and change boundaries
1. Before starting, verify the repository, active branch, HEAD commit, working-tree status, and requested scope.
2. The correct repository for this work is `realsifocopypaste333/sifo-ai-model`, and the working branch is `sifo-ai-native-004`. The `master` branch must remain unchanged.
3. Do not switch to another repository or branch. Do not merge, rebase, reset, force-push, or modify master as a shortcut.
4. Do not modify source code, JavaScript, workflows, tests, configuration, architecture, or dependencies outside the explicitly authorized scope.
5. Do not create commits or push unless explicitly requested or authorized. A requested documentation change must remain limited to the relevant document.

### 16.2 Mandatory execution order
The following steps must be performed in order. Do not skip, reorder, replace, or mark a step complete without evidence.

1. **Verify context:** confirm repository, branch, HEAD, Git status, and task instructions.
2. **Read the source of truth:** read the roadmap, relevant architecture/contracts, existing implementation, and relevant change history.
3. **Establish a baseline:** run relevant checks/tests before changing anything; record baseline results and pre-existing failures.
4. **Define scope:** identify files, components, dependencies, expected behavior, risks, and acceptance criteria. Do not expand scope without authorization.
5. **Analyze before editing:** trace data flow, callers, API contracts, compatibility, state, and cross-component impact. Base the diagnosis on evidence.
6. **Implement narrowly:** make the smallest change that actually satisfies the requirement while preserving approved contracts and architecture.
7. **Audit the change:** inspect the diff, changed files, potential regressions, security, compatibility, and documentation consistency.
8. **Verify in layers:** run the most targeted tests first, followed by integration tests, quality checks, and the available relevant full suite.
9. **Fix and re-test:** on any failure, return to root-cause diagnosis and repeat the fix cycle until acceptance criteria are met.
10. **Final inspection:** confirm there are no out-of-scope changes, hidden errors, or unsupported claims, and that evidence is available.
11. **Report:** state the changes, affected files, tests run, actual results, remaining limitations, and Git status honestly.

### 16.3 Error-resolution protocol: continue until genuinely fixed
Every error blocks completion of the affected stage.

1. Capture the complete error message, stack trace, logs, command, environment, dependency versions, and reproduction steps.
2. Reproduce the error in a controlled manner. Distinguish newly introduced failures from baseline failures.
3. Trace the root cause at its source: callers and callees, data flow, state, contracts, dependencies, configuration, resources, concurrency, and component interactions as relevant.
4. Form testable hypotheses and use checks/tests to confirm or reject them.
5. Fix the underlying cause, not merely the symptom. Do not hide errors by swallowing exceptions, disabling tests, lowering acceptance criteria, suppressing logs, or adding a fallback that violates the contract.
6. Add or update regression tests only when test changes are in scope and authorized.
7. Re-run the reproducer, relevant tests, integration tests, and regression checks.
8. If the failure remains, repeat diagnosis and repair. Do not proceed to dependent stages.
9. If resolution requires an unapproved architecture, workflow, test, dependency, user-data, or destructive change, stop at the safe boundary, explain the evidence and required approval, and do not make unilateral changes.
10. An error is resolved only when the reproducer no longer produces it and relevant verification passes. If the environment prevents verification, mark it unverified—never claim success.

### 16.4 Prohibitions and quality gates
- Never skip a step because a change appears small or straightforward.
- Never change roadmap order, contracts, or acceptance criteria without explicit approval.
- Never make unrelated changes, broad refactors, or destructive cleanup as a side effect.
- Never change workflows or tests before authorization.
- Never remove, disable, or weaken checks to make CI appear green.
- Never claim a test passed unless it was actually run.
- Never proceed to a dependent stage while the previous stage is failing.
- Every stage must have evidence: changes made, verification commands, actual results, and a proceed/hold decision.

### 16.5 Changes to this contract
This contract is mandatory and must not be edited, deleted, bypassed, or weakened unilaterally during development. It may only be changed after the user explicitly approves the proposed change. If a new instruction conflicts with this contract or the roadmap's fixed boundaries, stop the conflicting action and request clarification before changing direction.

## 17. Final product objective and end-to-end acceptance target

The final product objective is to deliver a usable SIFO AI knowledge-chat system through a real web browser. A user must be able to ask a question in SIFO Web Chat and receive a substantive, well-structured, encyclopedia-style answer—comparable in breadth and organization to a complete Wikipedia article—based on the model's actual inference and traceable knowledge sources.

The complete knowledge-task acceptance target is **under 15 minutes**, measured from the user's submitted request until the final answer is available in the browser. This is an end-to-end target for a defined knowledge-acquisition-and-answer task, not a requirement that every ordinary chat turn take 15 minutes or a guarantee that every possible topic can be exhaustively covered in that time. The benchmark must define the topic, source scope, expected coverage, answer-quality rubric, hardware, cache state and network conditions before timing begins.

The end-to-end flow must work as one integrated system:

1. The user opens SIFO in a supported browser and submits a question.
2. The SIFO web application sends the request to the SIFO-owned backend and native model runtime.
3. The model performs real inference; static/demo text and fabricated responses do not qualify.
4. The knowledge pipeline searches or acquires relevant material from configured, permitted sources, preserving source URLs/identifiers, retrieval timestamps, content hashes and provenance.
5. The ingestion pipeline parses, chunks, indexes and stores the permitted material in SIFO's persistent knowledge store.
6. Retrieval returns relevant stored passages with source attribution; the answer orchestrator combines retrieved evidence with model inference.
7. The browser displays a complete, readable, structured answer with references and clear disclosure when coverage is partial or evidence is unavailable.
8. A follow-up question can retrieve the stored knowledge again, demonstrating persistence rather than relying only on transient prompt context.

A successful acceptance run must demonstrate all of the following:
- Browser-based chat works in real Chromium or another explicitly supported real browser.
- A real SIFO-managed model and the intended inference backend are active; no canned answer, mock model, external AI API or silent fallback may stand in for SIFO inference.
- Knowledge acquisition uses configured and permitted sources, and records provenance; it must respect robots, licenses, access controls, rate limits and applicable source terms.
- Knowledge is durably stored, indexed, retrieved and reusable in a later turn or session.
- The answer is materially complete for the declared test scope, accurate against its sources, organized with useful headings and explanations, and includes citations/references. “Complete” means meeting the documented test rubric, not copying Wikipedia or claiming exhaustive coverage of all human knowledge.
- The entire measured knowledge-task flow finishes in less than 15 minutes under the published test conditions.
- Logs, timing measurements, model/runtime profile, source manifest, retrieval evidence, browser transcript and test report are retained as verifiable artifacts.
- Failure, timeout, unavailable sources, incomplete retrieval and unsupported model/runtime conditions are reported honestly; they must never be disguised as success.

The release gate is **end-to-end acceptance**, not merely a passing unit suite, a successful build, a running server, a software-Vulkan test, or a rendered chat interface. All critical components—browser UI, API/backend, native inference, knowledge acquisition, parsing/indexing, persistent storage, retrieval, answer orchestration and source presentation—must work together in the same acceptance scenario. Hardware acceleration claims must be supported by evidence from the actual target device; software Vulkan qualification alone does not prove physical AMD GPU acceleration.

This objective defines the product destination and acceptance outcome. It does not claim that these capabilities are already implemented. Existing architecture constraints, model/backend requirements, the mandatory development-process contract and ordered engineering gates remain in force.

## 18. Full-length content integrity and no-truncation requirement

SIFO must preserve and deliver the complete content requested by the user. It is strictly prohibited to silently abbreviate, summarize in place of the requested full content, omit sections, replace material with ellipses or placeholders, or truncate generated or acquired content while presenting it as complete.

This requirement applies to knowledge acquisition, source extraction, parsing, chunking, indexing, retrieval, answer composition, persistent storage, browser rendering, export and download. Every stage must preserve content boundaries, ordering, provenance and integrity metadata. Chunking is a transport and storage strategy; it must never be used as a reason to discard or rewrite content.

### 18.1 Large-content scale

The architecture must support content collections and composed knowledge artifacts ranging from thousands to millions and, where storage and resource budgets permit, billions of characters. Billion-character scale refers to complete persisted collections or documents delivered through a managed sequence of parts; it is not a promise that one model context, one HTTP response, one browser DOM view or one synchronous chat message can hold or transmit a billion characters at once.

The system must use bounded-memory streaming, independently addressable chunks, durable manifests, incremental processing, pagination/part navigation and resumable delivery. It must not load an entire very large artifact into RAM merely to display or export it.

### 18.2 Completeness and integrity controls

For every large artifact, SIFO must:
1. Record the requested scope and expected completeness criteria before processing.
2. Maintain a manifest with stable artifact identity, ordered chunk identifiers, character/byte counts, source provenance and integrity hashes.
3. Preserve the exact acquired source content where permitted, separately from normalized, parsed, indexed or generated representations.
4. Track each processing stage so missing, duplicate, reordered, failed or unprocessed chunks are detectable.
5. Verify chunk counts, ordering, byte/character totals and hashes before marking an artifact complete.
6. Display explicit progress, completed/remaining parts and a reliable resume point in the browser.
7. Allow users to navigate, search, retrieve, export and download the complete persisted result without requiring it to fit in one chat response.
8. Keep citations and source attribution attached to the relevant parts of the content.
9. Report any inaccessible, unavailable, restricted or failed source and any incomplete section; never label partial coverage as complete.
10. Preserve the original full result when creating shorter summaries or extracts; summaries must be separately labeled derivative views and must never replace the full artifact.

### 18.3 No silent shortening or false completion

The default behavior for a request for complete or full-length content is full-content mode. SIFO must not silently switch to summary mode because of token limits, context limits, response limits, browser limits, timeouts, memory pressure or storage pressure. If a limit is reached, SIFO must checkpoint the work, explain the constraint, preserve completed parts, and offer/resume the remaining parts without losing prior output. A result may be marked **complete** only after all required parts and integrity checks pass.

### 18.4 Timing and capacity qualification

The under-15-minute end-to-end target in Section 17 applies to a clearly defined, bounded acceptance workload whose scope, source set, completeness rubric, hardware, network and cache conditions are published. Large-scale capacity must be measured separately using documented workload sizes (including multi-million and billion-character persistence/streaming tests where practical), throughput, peak RAM/VRAM, disk use, resume behavior and integrity verification. SIFO must not claim that a billion-character artifact can be researched, generated and delivered in under 15 minutes unless a reproducible benchmark proves that exact workload and quality target on the declared hardware.

These requirements do not authorize bypassing source licenses, access controls, robots policies, copyright restrictions, privacy requirements or configured resource limits. They define content integrity and delivery behavior, not permission to collect or reproduce every source.
