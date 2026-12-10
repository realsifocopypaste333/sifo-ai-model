# SIFO AI Model

**Local-first, FLOSS AI orchestration with SQLite state, Git-versioned workflows, and optional specialist models.**

SIFO is designed to make deterministic local automation the primary execution path. An LLM is an optional specialist—not a required control plane.

## Non-negotiable design goals

- Debian Testing / GNU/Linux first; Python-based core.
- SQLite is the operational source of truth for runs, tasks, events, memory indexes, and audit records.
- Git versions workflows, policies, prompts, skills, and project definitions. Runtime state and secrets never belong in Git.
- Ollama is an optional local model runtime. Detect and use the user's existing Ollama installation; never reinstall, rebuild, or change its Vulkan configuration automatically.
- Hermes Agent integration must support a real tool-call round trip with explicit permissions and audit records.
- Resource target: 2 GB system RAM and 2 GB GPU/UMA as the minimum design profile. This is a target to benchmark, not a guarantee that every model fits.
- FLOSS-first dependencies and reproducible setup.

## Architecture

1. **Core engine** — deterministic task graph, policy/rule evaluation, retries, cancellation, and verification.
2. **SQLite store** — transactional run state, task state, event log, idempotency keys, and migration history.
3. **Git orchestration** — versioned workflows/policies/skills with safe commit and rollback boundaries.
4. **Tool adapters** — filesystem, shell (allowlisted), Git, tests, LSP, and optional Hermes bridge.
5. **Model adapter** — optional Ollama HTTP API adapter; no dependency on model availability for deterministic tasks.
6. **Resource manager** — inspect host memory and GPU/UMA availability; enforce configurable budgets before model load.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
sifo doctor
sifo init
sifo ollama status
sifo db-check
```

The CLI must not modify Ollama or GPU settings. `sifo ollama status` is read-only.

## Repository layout

- `src/sifo/core`: engine, policy, task graph
- `src/sifo/storage`: SQLite schema and repositories
- `src/sifo/gitops`: Git-backed workflow/policy versioning
- `src/sifo/adapters`: Ollama and external-agent adapters
- `src/sifo/tools`: deterministic tools and verification
- `workflows/`, `policies/`, `skills/`: user-controlled, Git-versioned definitions
- `tests/`: unit, integration, and safety tests
- `docs/`: architecture, contracts, operations, and roadmap

## Safety

No destructive command runs without explicit approval. Shell execution is disabled by default and allowlisted. Secrets, tokens, model weights, caches, databases, and virtual environments must never be committed. See [SECURITY.md](SECURITY.md).

## Status

This repository is being rebuilt from a clean working tree. Features are implemented incrementally and must be backed by tests; roadmap items are not claims of completion.

License: AGPL-3.0-or-later. Third-party components retain their own licenses.
