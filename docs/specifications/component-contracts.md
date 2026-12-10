# SIFO component contracts — shared interface specification

**Version:** 1.1 draft  
**Applies to:** Every engine, adapter, worker and API boundary

## 1. Dependency direction

- Domain engines depend on shared contracts, not concrete adapters.
- Adapters implement interfaces owned by the relevant domain.
- The composition root wires concrete implementations.
- Shared contracts do not import web frameworks, database drivers, neural runtimes or GPU libraries.
- Engines do not import another engine's private implementation modules.

For example, Cognitive Engine may depend on a backend-neutral model gateway contract; it must not import a particular llama.cpp binding.

## 2. Component identity

Every component declares:
- Stable ID matching a documented namespace, e.g. core.config or neural.gateway.
- Component version and contract version.
- Required and optional dependencies.
- Required/optional readiness classification.
- Resource class and maximum concurrency.
- Lifecycle state and lifecycle-attempt ID.

IDs must be unique. Dependency graphs must be acyclic and validated before any component starts.

## 3. Request context

Every cross-component operation receives an explicit context:

| Field | Required | Meaning |
|---|---:|---|
| request_id | Yes | Unique operation ID |
| correlation_id | Yes | Links related operations |
| created_at | Yes | RFC 3339 UTC timestamp |
| deadline_at | Yes | Absolute deadline |
| caller | Yes | Calling component ID |
| tenant_scope | No | Isolation boundary if multi-user |
| project_scope | No | Project boundary |
| trace_level | No | minimal, normal or diagnostic |
| cancellation | No | Cooperative cancellation handle |

Context must be passed explicitly. Do not rely on mutable globals or hidden thread-local state.

## 4. Result and error envelope

Success contains a typed data payload, safe warnings, provenance references where relevant, and optional duration/component version.

Failure contains a typed shared error, retryability and correlation ID. Partial results are permitted only when the operation contract explicitly defines partial-success semantics.

Never overload null, empty strings or magic numbers to represent different failures.

## 5. Lifecycle

All components use the lifecycle defined in Phase 1 Core Foundation:
- configure is synchronous and side-effect-free.
- start and stop are asynchronous and bounded.
- health is a synchronous immutable snapshot.
- close is asynchronous, idempotent final cleanup.
- restart creates a new component instance and lifecycle-attempt ID.

Constructors must not acquire external resources. Blocking operations must not run on the asyncio event loop.

## 6. Deadlines, cancellation and idempotency

- Every potentially blocking operation accepts a deadline.
- Cancellation is cooperative and checked at safe boundaries.
- Caller timeout does not prove that underlying work stopped; components report actual cancellation/termination.
- Cleanup uses the shared shutdown deadline.
- Retries require explicit idempotency semantics.
- A retry must not duplicate writes, purchases, training jobs or external side effects.
- Uninterruptible or untrusted workloads require process isolation and OS-level termination limits.

## 7. Resource declaration

Each component declares known baseline/peak memory, CPU intensity, disk I/O behavior, maximum concurrency, unloadability and cancellation support. Estimates are advisory until benchmarked; runtime measurements take precedence.

## 8. Trust, scope and provenance

- Validate payloads at component boundaries.
- Preserve source/provenance references across transformations.
- Label sensitive fields and redact them from logs.
- User input, retrieved content, model output and tool output are untrusted until verified.
- Returned metadata cannot elevate permissions.
- Cross-project or cross-tenant access requires explicit scope authorization.
- Skills cannot write directly to internal SQLite tables; they use owned service interfaces.

## 9. Version compatibility

Use semantic versioning for contracts:
- Major: breaking behavior or payload change.
- Minor: backward-compatible capability/field addition.
- Patch: non-breaking correction or clarification.

Consumers declare compatible ranges. Unsupported major versions fail during composition, before service readiness.

## 10. Prohibited coupling

- Cognitive Engine does not manage backend-specific model loading.
- Neural Engine does not own conversation history or user policy.
- Memory Engine does not execute skills or shell commands.
- Skill packages do not mutate internal database tables directly.
- Model Factory does not replace active production artifacts without evaluation and explicit promotion.
- API adapters do not bypass authentication, validation, rate/resource limits or audit.
- Training workers do not mutate active serving artifacts in place.

## 11. Contract test requirement

Every engine and adapter must prove:
1. Request context acceptance and correlation propagation.
2. Correct typed success/error envelopes.
3. Deadline and cancellation behavior.
4. Lifecycle and health reporting.
5. Resource declaration and bounded concurrency.
6. Scope and provenance preservation.
7. Compliance with prohibited-coupling rules.
