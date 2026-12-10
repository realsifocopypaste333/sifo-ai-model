# Development roadmap

This roadmap is staged. Each phase has exit criteria; a phase is not complete merely because directories, stubs or documentation exist.

## Phase 0 — Project foundation

- [x] Create independent repository.
- [x] Define initial vision, architecture direction and license policy.
- [ ] Add code-of-conduct and security workflows.
- [ ] Establish Python packaging, formatting, linting, typing and test configuration.
- [ ] Define architecture decision record (ADR) template and versioning policy.

**Exit:** reproducible development environment, project metadata, CI and accepted architecture boundaries.

## Phase 1 — Core contracts and resource baseline

- [ ] Define configuration schema and validation.
- [ ] Define component lifecycle and dependency injection boundaries.
- [ ] Define structured logging, errors and health reporting.
- [ ] Add resource measurement for RSS/PSS, CPU, disk and latency.
- [ ] Establish baseline tests on a clean Debian environment.

**Exit:** minimal process starts, validates config, reports health/resources and shuts down cleanly.

## Phase 2 — Neural runtime abstraction

- [ ] Define backend and model interfaces.
- [ ] Implement one backend adapter selected after compatibility testing.
- [ ] Add model registry, tokenizer metadata and lifecycle controls.
- [ ] Implement bounded inference requests and cancellation.
- [ ] Add Ollama-compatible and OpenAI-compatible adapter specifications.
- [ ] Test that native SIFO operation does not require Ollama.

**Exit:** native API can run a supported model backend without a mandatory Ollama service.

## Phase 3 — Deterministic Python intelligence

- [ ] Intent/rule interface and deterministic task handlers.
- [ ] Retrieval and local search interface.
- [ ] Math, structured data and code-analysis tool interfaces.
- [ ] Task verification and explicit uncertainty reporting.
- [ ] Capability tests that do not call a neural model.

**Exit:** a defined set of useful tasks completes without neural generation or external AI tokens.

## Phase 4 — Cognitive engine

- [ ] Task graph and goal model.
- [ ] Context selection and budget manager.
- [ ] Planner, tool router and execution controller.
- [ ] Result verification, reflection and synthesis interfaces.
- [ ] Failure recovery, timeouts and cancellation.

**Exit:** deterministic orchestration can plan, execute and verify bounded workflows.

## Phase 5 — Memory and knowledge

- [ ] SQLite schema, migrations and backup/restore.
- [ ] Working, episodic, semantic, procedural and project memory boundaries.
- [ ] Full-text search and metadata filters.
- [ ] Provenance, confidence, timestamps and conflict handling.
- [ ] Optional Git versioning for selected human-readable artifacts.
- [ ] Context retrieval and summarization policies.

**Exit:** conversation/knowledge history persists outside the model context and can be retrieved with provenance.

## Phase 6 — Dynamic skill ecosystem

- [ ] Skill manifest and schema.
- [ ] Discovery, installation, versioning and dependency checks.
- [ ] Permission model and sandbox boundary.
- [ ] Skill test harness and compatibility declarations.
- [ ] Audit trail, disable/uninstall and rollback.

**Exit:** skills can be added, validated, permissioned, tested and removed safely.

## Phase 7 — Model factory

- [ ] Model metadata and provenance registry.
- [ ] Architecture and tensor compatibility checks.
- [ ] Checkpoint integrity validation.
- [ ] Conversion adapters for supported architectures.
- [ ] GGUF conversion/quantization only where toolchain support is confirmed.
- [ ] Model smoke tests, quality evaluation and resource benchmarks.
- [ ] Artifact signing/checksums and rollback.

**Exit:** supported source models can be reproducibly prepared, evaluated and registered.

## Phase 8 — Learning and training workflows

- [ ] Separate knowledge updates from parameter learning.
- [ ] Incremental classifiers/rankers where suitable.
- [ ] Dataset versioning, filtering and provenance.
- [ ] Optional adapter/LoRA worker on suitable hardware.
- [ ] Training evaluation, regression checks and rollback.
- [ ] Explicit separation between inference host and training worker.

**Exit:** safe, measurable learning workflows exist; unsupported hardware workloads are rejected clearly.

## Phase 9 — Original neural architecture research

- [ ] Define research hypotheses and target tasks.
- [ ] Build small reproducible experiments and baselines.
- [ ] Compare recurrent, state-space, attention and hybrid approaches.
- [ ] Establish data, compute, evaluation and reproducibility requirements.
- [ ] Publish results including negative results and limitations.

**Exit:** independently validated research prototype, not an unsubstantiated claim of superiority.

## Phase 10 — Release and long-term optimization

- [ ] Debian packaging and systemd service.
- [ ] Optional Podman deployment.
- [ ] Upgrade, backup, restore and rollback procedures.
- [ ] API compatibility matrix.
- [ ] Security review and performance regression suite.
- [ ] Documented stable release criteria.

## Cross-phase acceptance gates

Every feature must include tests, documentation, error behavior, security review, license/provenance review and resource impact. Claims about speed, quality or memory must include reproducible benchmarks and hardware/software details.
