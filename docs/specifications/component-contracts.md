# SIFO component contracts — shared interface specification

**Version:** 1.0 draft  
**Applies to:** All engines and adapters

This document defines cross-engine rules. Engine-specific interfaces are added in their respective phases and must remain compatible with these shared contracts.

## 1. Dependency direction

The dependency direction is inward toward stable contracts:

- Domain engines may depend on shared contracts.
- Adapters implement domain interfaces.
- The composition root wires concrete implementations.
- Shared contracts must not import concrete neural, database, skill or web frameworks.
- No engine may import another engine's private implementation module.

Example: Cognitive Engine may depend on a ModelGateway contract, but it must not import a specific llama.cpp Python binding. Neural adapters implement that gateway.

## 2. Common envelope

Every cross-component operation carries a request context:

| Field | Type | Required | Meaning |
|---|---|---:|---|
| request_id | UUID string | Yes | Unique operation identifier |
| correlation_id | UUID/string | Yes | Links related operations |
| created_at | RFC 3339 UTC | Yes | Request creation time |
| deadline_at | RFC 3339 UTC | Yes | Absolute operation deadline |
| caller | component identifier | Yes | Originating component |
| tenant_scope | string/null | No | Isolation boundary if multi-user |
| project_scope | string/null | No | Project context |
| trace_level | enum | No | Minimal/normal/diagnostic |
| cancellation_token | runtime handle | No | Cooperative cancellation |

The context is passed explicitly. It must not be stored in a mutable global variable or inferred from thread-local state without a documented reason.

## 3. Result envelope

A successful operation returns:
- ok = true
- A typed data payload.
- A list of safe warnings, possibly empty.
- Provenance references where data was retrieved or transformed.
- Execution duration and component version where useful.

A failed operation returns:
- ok = false
- A typed error matching the shared error contract.
- Whether retry is safe.
- No partial success unless the operation explicitly defines partial-result semantics.

Do not use None, empty strings or magic numeric values to represent multiple failure types.

## 4. Component identity and lifecycle

Every component declares:
- Stable component ID, e.g. core.config, neural.gateway.
- Component version.
- Contract/API version.
- Required and optional dependencies.
- Required/optional classification for readiness.
- Resource class.
- Lifecycle state.

Lifecycle states and transitions are defined in the Phase 1 Core Foundation specification.

## 5. Timeouts and cancellation

- Every potentially blocking operation accepts a deadline or timeout.
- Cancellation is cooperative and checked at safe boundaries.
- A caller timing out does not imply the underlying operation stopped; the component must report cancellation/termination status.
- Cleanup has its own bounded timeout.
- Retries require an idempotency policy and must not duplicate writes or training jobs.

## 6. Resource declaration

A component declares:
- Baseline memory estimate if known.
- Peak memory estimate if known.
- CPU intensity class.
- Disk read/write behavior.
- Maximum concurrency.
- Whether it can be unloaded safely.
- Whether it supports cooperative cancellation.

Estimates are hints until validated by measurement. Runtime metrics override static estimates for operational decisions.

## 7. Data and trust

- Payloads are schema-validated at boundaries.
- Provenance is preserved when data crosses subsystem boundaries.
- Sensitive fields are labeled and redacted.
- User content, retrieved content, model output and tool output are untrusted unless independently verified.
- A component cannot elevate its own permission level by returning metadata in its output.
- Cross-project data access requires an explicit scope check.

## 8. Version compatibility

Each contract has a semantic version:
- Major: breaking behavior or payload changes.
- Minor: backward-compatible fields/capabilities.
- Patch: clarifications and non-breaking corrections.

Consumers declare the compatible contract range. Unsupported major versions fail at startup with a clear compatibility error.

## 9. Prohibited coupling

- Cognitive Engine must not know backend-specific model loading details.
- Neural Engine must not own conversation history or user policy.
- Memory Engine must not execute skills or shell commands.
- Skill packages must not write directly to internal SQLite tables.
- Model Factory must not replace a production model without evaluation and explicit promotion.
- API adapters must not bypass authentication, validation, resource limits or audit hooks.
- Training workers must not mutate the active serving artifact in place.

## 10. Contract test requirement

Every engine and adapter supplies tests proving:
1. It accepts the declared request context.
2. It returns the shared result/error envelope.
3. It obeys deadlines and cancellation.
4. It exposes health and lifecycle state.
5. It declares resource behavior.
6. It preserves scope and provenance.
7. It does not violate prohibited coupling.

These contracts are deliberately backend-neutral. Concrete signatures and schemas are added with the engine that owns them.
