# SIFO Roadmap

## Principles

- Deterministic local execution before AI.
- SQLite owns operational state; Git owns versioned definitions.
- Ollama Vulkan is treated as an existing user-managed runtime. Detection is read-only by default.
- 2 GB RAM + 2 GB GPU/UMA is the minimum design target; publish measured limits per model and workload.
- No hidden network calls, telemetry, auto-downloads, or destructive actions.

## Phase 0 — Clean foundation
- [x] Reset tracked source tree on the default branch for a clean rebuild.
- [ ] Establish packaging, CLI, CI, linting, and test baseline.
- [ ] Adopt the official OLMo 3 architecture source from `allenai/OLMo-core` (source code only; do not download OLMo 3 pretrained checkpoints or weights).
- [ ] Build a compact OLMo-derived configuration with newly initialized weights, sized by parameter/memory budget; document that it is OLMo-derived, not an official released OLMo 3 model.
- [ ] Implement SQLite tensor-chunk storage, lazy layer loader, bounded cache, prefetch, and PyTorch runtime adapter.
- [ ] Define threat model, permissions, and configuration schema.

## Phase 1 — SQLite orchestration core
- [ ] Versioned SQLite migrations and integrity checks.
- [ ] Runs, tasks, dependencies, events, locks, retries, and idempotency.
- [ ] Deterministic scheduler and state-machine validation.
- [ ] Crash recovery and concurrent writer tests.

## Phase 2 — Git orchestration
- [ ] Git-backed workflow, policy, and skill registry.
- [ ] Validate before commit; atomic change sets; rollback and provenance.
- [ ] Never track runtime DBs, credentials, virtualenvs, caches, or model weights.
- [ ] Local and remote sync with clean-tree checks and safe fast-forward behavior.

## Phase 3 — Deterministic local coding engine
- [ ] Python AST inspection, Ruff, pytest, and LSP diagnostics.
- [ ] C/C++ (clangd), Rust (rust-analyzer), Go (gopls) adapters.
- [ ] Rule engine and bounded repair proposals.
- [ ] Verify every repair with tests; no AI token required for deterministic checks.

## Phase 4 — Existing Ollama integration
- [ ] Read-only detection of existing Ollama endpoint and installed models.
- [ ] Vulkan remains user-managed; no reinstall, rebuild, or configuration mutation.
- [ ] Model capability and memory preflight; graceful no-model mode.
- [ ] Download only after explicit model selection and confirmation.
- [ ] Benchmark 2 GB RAM / 2 GB GPU-or-UMA profile before claiming compatibility.

## Phase 5 — Hermes Agent bridge
- [ ] Real tool-call request/response loop, not text-only imitation.
- [ ] Tool schemas, permission scopes, timeouts, cancellation, and audit trail.
- [ ] Local deterministic tools remain available when Hermes/model is offline.

## Phase 6 — Memory and adaptive workflows
- [ ] SQLite-backed searchable project memory with provenance.
- [ ] Explicit retention, export, and deletion policies.
- [ ] Feedback-driven policy suggestions; human approval before activation.

## Phase 7 — Hardening and release
- [ ] Security review, reproducible builds, offline tests, packaging.
- [ ] Resource benchmarks on low-memory hardware.
- [ ] Debian Testing install/upgrade/uninstall documentation.

## Acceptance gates

A phase is complete only when tests, documentation, and reproducible verification pass. Never mark a feature complete merely because its interface or placeholder exists.
