# SIFO Native SQLite-Git — Fast-Track Product & Engineering Roadmap

> **Status:** authoritative target architecture. This roadmap describes planned capabilities, not a claim that they are already implemented.
> **Non-negotiable:** SQLite-Git is an active orchestration and execution-control system, not a passive model-file format. SIFO owns native inference. Stock Ollama and llama.cpp are not inference backends.

## 1. Product vision

Build SIFO as a continuously extensible local AI platform:

- **Universal native AI engine:** import compatible pretrained models from multiple architecture families into SIFO Model IR and execute supported models directly from SQLite-backed tensors through SIFO CPU/Vulkan runtimes. OLMo 3 Stage 4 is the first reference adapter, not the platform's only model.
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
3. Native SIFO CPU reference and SIFO Vulkan execution are the only inference implementations for SIFO models.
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

### Gate B — complete CPU reference graph
- Implement exact OLMo 3 embedding, RMSNorm, Q/K normalization, projections, attention, gated MLP, residuals, final norm and output head.
- Implement prefill/decode, causal and sliding-window masks, layer-specific RoPE/YaRN, KV cache, sampling and stop rules.
- Compare intermediate activations and logits with pinned Transformers/PyTorch oracle.
- Fail closed on unknown config, missing tensors or unsupported semantics.

### Gate C — full Vulkan backend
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

**Product requirement:** SIFO chat must evolve beyond typed text and allow users to attach files directly to a conversation. This is a planned capability; the current chat does not yet implement a general attachment picker, upload API or file-processing pipeline.

### 15.1 User experience

- Attach one or many files through a file picker or drag-and-drop.
- Display file name, detected type, size, preview and processing state.
- Show upload progress and support cancel, retry and remove.
- Keep attachments associated with the correct conversation/message.
- Allow follow-up questions against retained attachments within user-controlled retention settings.
- Provide explicit deletion of originals, extracted content and derived artifacts.

### 15.2 Target file categories

- Documents: PDF, DOCX, ODT, RTF, TXT and Markdown.
- Spreadsheets and data: XLSX, CSV, JSON, XML and other validated tabular formats.
- Presentations: PPTX and supported slide documents.
- Images: PNG, JPEG, WebP and other tested raster formats.
- Audio: WAV, MP3, FLAC, M4A, OGG and supported audio tracks.
- Video: MP4, MKV, WebM, MOV and other explicitly supported containers.
- Source code and logs: text-based code, configuration and diagnostic files.
- Archives: only explicitly supported formats, inspected under strict expansion and path limits.

Support must be based on tested parser/decoder compatibility, not file extension alone.

### 15.3 SQLite-managed attachment architecture

Use a dedicated attachment subsystem, separate from model tensor tables:
- SQLite catalog for file identity, conversation references, detected type, size, hashes, parser version, processing state and retention metadata.
- Bounded, independently addressable chunks or content-addressed objects for large binary files.
- Derived artifact manifests for document text, page/sheet locations, OCR, transcripts, keyframes, thumbnails and timestamps.
- Checksums and provenance for originals and all derived artifacts.
- Resumable upload, cancellation and cleanup of incomplete temporary data.

The physical storage arrangement must be benchmarked. Large uploads must not become a single unbounded in-memory object or be mixed into model weight records.

### 15.4 Modality-aware processing

- Documents and code: safe local text/structure extraction with page or source references.
- Spreadsheets: bounded sheet/table extraction and cell context.
- Images: local OCR and a compatible SIFO-native vision model where available.
- Audio: local decoding and speech-to-text, followed by audio-model support when available.
- Video: metadata and thumbnails, selected keyframes, audio extraction and timestamped transcripts.

The current OLMo 3 reference checkpoint is text-focused. Document extraction may produce text context, but raw image/audio/video understanding requires appropriate processors and compatible models. Never represent an unsupported raw modality as if the model understood it.

### 15.5 Security and privacy

- Enforce per-file, per-message, per-conversation and total-storage quotas.
- Validate signatures, MIME types and parser support; do not trust file extensions.
- Never execute uploaded code, scripts, macros or embedded active content.
- Parse in restricted workers with CPU, memory, time and output limits.
- Defend against archive traversal, symlink escapes, decompression bombs and malformed files.
- Treat all extracted content as untrusted data; file text cannot override SIFO policy.
- Keep uploaded data local by default. Any external processing must be opt-in, disclosed and consent-based.
- Ensure deletion cleans up original files, extracted text, caches and derived artifacts.

### 15.6 Acceptance gates

- Multi-file UI flows work for upload, progress, cancellation, retry and deletion.
- Supported formats are verified by file-signature and parser tests.
- Failed or incomplete files are never marked ready.
- Original and derived artifacts have verifiable hashes and provenance.
- Document answers can identify page/sheet references where supported.
- Image/audio/video workflows use compatible local processors and models.
- No attachment is executed, and adversarial files fail safely.
- Retention and deletion work across all attachment artifacts.
- Tests cover quota limits, parser failures, cancellation, cleanup, privacy and prompt-injection cases.

Delivery stages and detailed examples are maintained in the [Chat Attachments and Multimodal Input Wiki](wiki/16-Chat-Attachments-and-Multimodal-Input.md).
