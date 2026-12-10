# Architecture and boundaries

## Source-of-truth split
- Git: declarative workflows, policies, skills, schemas, and source code.
- SQLite: runtime runs, task state, event history, idempotency, locks, and indexed project memory.
- Filesystem: user workspaces and explicitly configured artifacts.
- Ollama: optional inference endpoint; model files remain in Ollama's own storage.

## Execution path
Request -> validated plan -> policy evaluation -> deterministic task graph -> tool adapter -> verification -> SQLite event/result. A model may propose a plan or specialist output, but policy validation and execution remain deterministic.

## Resource policy
The 2 GB RAM / 2 GB GPU-or-UMA profile is a minimum target for the orchestrator and carefully selected small models. Integrated GPU memory is shared with system RAM and must not be double-counted. The resource manager must measure available memory and reject unsafe model loads rather than promise universal fit.

## Failure behavior
The system must work without Ollama, network access, or Hermes. Every external adapter has timeouts, bounded retries, cancellation, and structured errors.
