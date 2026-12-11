# SIFO Federated SQLite-Git Orchestration and Auxiliary Model Council

## Objective

SIFO is a coordinated system of multiple SQLite databases, multiple Git repositories and multiple specialist pretrained models. They cooperate through explicit contracts and a central control plane. Multiplicity must improve isolation, recoverability and parallel work—not create uncontrolled duplication.

## 1. Federated SQLite topology

Use separate database files with clear ownership. The initial logical topology is:

| Database | Owns |
|---|---|
| control/sifo_core.db | global IDs, configuration revisions, service registry, database registry, repository registry, health and coordination leases |
| orchestration/sifo_tasks.db | task DAGs, dependencies, priorities, attempts, worker leases, cancellation and durable task state |
| models/sifo_models.db | model manifests, source revisions, tokenizer/template metadata, tensor/chunk catalog and model availability |
| memory/sifo_memory.db | conversation/session references, memory records, retrieval metadata and retention policy |
| skills/sifo_skills.db | skill manifests, versions, capabilities, dependencies, trust, approval and health |
| storage/sifo_storage.db | chunk locations, codecs, hashes, archive inventories, tier migrations, cache policy and integrity jobs |
| telemetry/sifo_events.db | append-oriented event history, audit references, metrics aggregates and diagnostics |
| cache/sifo_cache.db | cache index, residency metadata, hit/miss/eviction statistics and cache admission decisions |

The topology is configurable. On small machines, several logical databases may be placed in one SQLite file using attached schemas only if operational isolation is not required; the default production topology keeps independently owned files. Do not create a database per tensor or per tiny task.

### Ownership and consistency

- Each database has one logical owner/service. Other services use versioned APIs or append commands; they do not casually write another service's tables.
- Every entity has a globally unique ID (UUID/ULID) and an origin/owner identifier.
- Each database has its own schema version, migration history, WAL policy, busy timeout, backup schedule and integrity checks.
- Use local ACID transactions. Do not pretend SQLite provides one atomic transaction across independent database files or hosts.
- Use a transactional outbox in the source database and idempotent inbox/consumer offsets in the destination. Events carry event_id, aggregate_id, aggregate_version, source_db, schema_version, occurred_at and correlation_id.
- For multi-database workflows, use a durable saga/state machine with compensating actions, retries, deadlines and reconciliation. A coordinator can resume after crash.
- Use ATTACH DATABASE only for bounded local maintenance/read operations, not as the distributed coordination protocol.
- WAL is per database; define checkpoint and backup policy. Never copy a live WAL database as if it were a consistent backup—use SQLite backup API or a coordinated snapshot.
- Eventual consistency is explicit: every projection reports source version and last applied event; reconciliation detects gaps and duplicates.
- No database stores raw secrets or model weights in Git. Large tensor payloads stay in the tiered storage layer and are referenced by content hash.

## 2. Multiple Git repositories

Git repositories are independent versioned units, registered in the control database and pinned by immutable commit IDs. A recommended logical split:

| Repository | Responsibility |
|---|---|
| sifo-core | CLI, config, lifecycle, public contracts and shared types |
| sifo-orchestrator | scheduler, DAG, event relay, saga coordinator and worker protocol |
| sifo-storage | SQLite catalog, tensor chunks, compression, 7-Zip archive import/export and cache manager |
| sifo-native-runtime | OLMo3 CPU graph, Vulkan kernels, tokenizer bridge and inference scheduler |
| sifo-model-registry | model manifests, source/license/provenance metadata and compatibility declarations |
| sifo-skills | first-party Python, Git, Shell, C, C++, Rust, data and quality skills |
| sifo-security | permission policies, sandbox profiles, signatures, audit and threat model |
| sifo-api | Ollama-compatible and OpenAI-compatible SIFO-owned protocol adapters |
| sifo-integration | end-to-end fixtures, compatibility matrix, release assembly and system acceptance |

These are target repository boundaries, not a claim that all repositories have already been created. Start with the current repository as the bootstrap/umbrella and split only when each component has a stable API and CI. Avoid empty repositories and premature fragmentation.

### Git federation rules

- A root workspace manifest pins each component repository URL, commit SHA, API compatibility range, license and digest.
- Use Git submodules or a SIFO-managed workspace lockfile; the lockfile is authoritative for reproducible builds. Never follow floating branch heads in a release.
- Each task gets an isolated worktree/branch in the repository it owns. Cross-repository tasks record a multi-repo change-set with all base and result SHAs.
- The integration orchestrator validates dependency compatibility, builds/tests affected repos, then creates an integration checkpoint. Promotion is atomic at the manifest level: either the complete compatible SHA set is activated or the previous set remains active.
- Keep source, schemas, policies, skill code and manifests in Git. Keep runtime DBs, weights, caches, user data, secrets and generated large artifacts out of Git.
- Git operations are serialized per repository; independent repositories can progress concurrently.
- Failed cross-repo promotion restores the previous workspace lockfile and leaves each repo's commits available for diagnosis.

## 3. Python auxiliary pretrained model council

Python is the integration/runtime language, not itself an AI model. SIFO may load multiple specialist pretrained models through optional Python adapters. The OLMo3 Stage 4 model remains the primary generative model; auxiliary models provide narrow, measurable capabilities and must never silently replace it.

| Role | Candidate family | Use |
|---|---|---|
| Embeddings | BGE-small, multilingual-e5-small, all-MiniLM-L6-v2 | semantic retrieval and memory indexing |
| Reranking | bge-reranker-base or a smaller supported reranker | reorder retrieved passages for relevance |
| Intent/routing | compact encoder classifier or a small instruction model | classify task type and choose skills/models |
| Code embeddings | compact CodeBERT-derived embedding models | code search and symbol/document retrieval |
| OCR/document extraction | PaddleOCR or Tesseract optional adapters | extract text from scanned documents; not a language model replacement |
| Speech recognition | compact Whisper-family checkpoint, optional | speech input if enabled |
| Cross-lingual retrieval | multilingual-e5 or BGE-M3 when resources permit | Indonesian/English retrieval |

Model selection is conditional on license, supported architecture, quality evaluation, quantization support, memory footprint and actual hardware benchmarks. Candidate names are suggestions, not pinned dependencies or a claim of tested compatibility.

### Python runtime adapters

- Transformers: broad architecture support and reference/parity tooling; heavyweight and optional.
- ONNX Runtime: optional CPU execution for supported auxiliary models; select execution providers explicitly.
- sentence-transformers: embedding/reranker adapter where its model architecture is supported.
- tokenizers: fast tokenizer support without loading a full training framework.
- Safetensors: safe tensor metadata/weight ingestion.
- NumPy: bounded CPU tensor operations and reference utilities.
- Zstandard: independently compressed tensor chunks.
- PyTorch: development oracle and optional specialist-model runtime, not a mandatory always-resident dependency.
- Vulkan backend: SIFO native inference path; do not silently substitute a third-party inference daemon.

Avoid installing all frameworks in the base package. Each model adapter is an optional skill/runtime pack with its own dependency lock, license metadata, model manifest, resource estimate, health check and evaluation suite.

## 4. Smart model and skill routing

A central Model Council routes requests by task, not by model popularity:

1. Inspect request intent, language, modality, sensitivity and required output.
2. Retrieve eligible model/skill capabilities from SQLite registry.
3. Filter by license, trust, hardware support, memory budget, latency target and availability.
4. Estimate RAM, VRAM, CPU, disk I/O and context/KV requirements.
5. Choose the smallest adequate specialist; use OLMo3 for general reasoning/generation.
6. Run retrieval and reranking only when they improve the task; do not invoke every model on every prompt.
7. Load on demand, enforce one global resource budget, and unload/evict when idle.
8. Record decision, model/skill revisions, measured cost, result quality and fallback reason.
9. Compare outcomes against evaluation sets and update routing weights only through versioned policy changes.

For a 2 GB RAM + 2 GB VRAM target, auxiliary models must be small/quantized and sequentially loaded. Never keep OLMo3, embeddings, reranker and speech models resident simultaneously by default. Use disk-backed model artifacts, bounded caches and admission control. If a request cannot fit, choose a smaller compatible model, reduce context/workload with user-visible disclosure, or reject it; never pretend it ran.

## 5. Evaluation and governance

- Maintain task-specific evaluation sets for Indonesian and English retrieval, code search, routing accuracy, reranking quality and generation.
- Measure model load/unload time, peak RSS, peak VRAM, disk reads, cache hit rate, latency and quality.
- Pin every model by immutable source revision and digest; record license and redistribution restrictions.
- No automatic downloading or activation of a new model without policy checks and user/system approval where required.
- Models are read-only pretrained artifacts by default. This project does not train from scratch; optional fine-tuning is outside the inference release path.
- Auxiliary models may recommend actions but cannot grant permissions, change policies or run tools without orchestrator authorization.

## 6. Delivery order

1. Implement database registry, ownership boundaries, migrations, event outbox/inbox, saga recovery and cross-database reconciliation.
2. Implement workspace manifest and multi-repository Git coordinator with immutable SHA pins and multi-repo checkpoints.
3. Implement model/skill registry contracts and one resource-aware Model Council.
4. Add one small embedding adapter and one reranker as optional packs; benchmark them before adding further models.
5. Integrate remaining specialists only when evaluation proves measurable value and hardware budgets allow.
6. Split the bootstrap repository into separate Git repositories only after component contracts and CI are stable.

## Status

This is the target architecture. The repository currently contains a single bootstrap Git repository and does not yet implement the complete federated database/repository coordinator or the auxiliary Model Council. Do not claim those features are operational until code, recovery tests and resource benchmarks pass.
