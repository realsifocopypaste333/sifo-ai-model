# Phase 1 — Core foundation and technical specification

**Status:** Specification draft v1.0 — implementation not started  
**Scope:** Runtime-independent foundations shared by every SIFO subsystem  
**Target environment:** Debian GNU/Linux first; portable Python package design  
**Primary constraint:** Support a constrained deployment profile on a machine with approximately 2 GB total system RAM

## 1. Purpose and exit boundary

This phase defines the contracts that later engines must obey. It does not implement inference, cognition, memory retrieval, skills, training or model conversion.

The phase is complete only when:
1. The package and module boundaries are agreed.
2. Configuration has a versioned schema and deterministic validation behavior.
3. Components have a common lifecycle and dependency boundary.
4. Errors, logs, health and resource measurements have stable contracts.
5. Startup, failure and shutdown behavior are specified.
6. The first implementation has tests for valid/invalid configuration, lifecycle ordering, failure cleanup and graceful shutdown.

A directory, abstract class or placeholder alone does not satisfy an exit criterion.

## 2. Non-goals

- No neural model is selected or loaded in this phase.
- No Ollama, llama.cpp or other runtime is a mandatory dependency.
- No database schema for long-term memory is frozen here.
- No plugin/skill code is executed.
- No remote service is required for the core process to start.
- No training workload is run.
- No claim is made that the full system already fits in 2 GB.

## 3. Runtime principles

### 3.1 Small core, optional capabilities

The base process must start using Python standard-library facilities and project code only. Optional packages are declared in feature-specific dependency groups and imported only when that feature is enabled or invoked.

A missing optional dependency must disable only the relevant capability and return a typed error. It must not make unrelated core functions unavailable.

### 3.2 Explicit construction

Components receive dependencies through constructors or a composition root. Avoid global mutable service registries and import-time initialization.

The composition root is responsible for:
- Loading and validating configuration.
- Constructing shared infrastructure.
- Registering components and their dependencies.
- Starting components in dependency order.
- Coordinating health, resource reporting and shutdown.

Components must not independently read arbitrary environment variables or construct hidden duplicate database/runtime clients.

### 3.3 No implicit privilege

The core has no general-purpose shell execution capability. Future tool/skill execution must pass through a separate permission and isolation boundary. Model-generated text is data, never an authorization decision.

## 4. Proposed source layout

The following is the target logical package layout. Create packages only when the corresponding implementation is ready; do not fill the tree with empty modules.

~~~text
src/sifo/
  __init__.py
  __main__.py
  bootstrap/
    application.py
    composition.py
  config/
    loader.py
    schema.json
    validation.py
  contracts/
    component.py
    errors.py
    health.py
    events.py
    resources.py
  observability/
    logging.py
    metrics.py
  resource_manager/
    monitor.py
    limits.py
  cli/
    main.py
tests/
  unit/
  integration/
  contract/
~~~

Later subsystems such as neural, cognitive, memory and skills are added in their own phases. Avoid importing them from the base bootstrap path.

## 5. Configuration contract

### 5.1 Sources and precedence

Configuration is loaded in this order, lowest to highest precedence:

1. Built-in safe defaults.
2. Optional system configuration file.
3. Optional user/project configuration file.
4. Explicit environment overrides using the SIFO__SECTION__KEY convention.
5. Explicit CLI overrides.

No secret should be committed to a configuration file. Secret values should be supplied through a protected file descriptor, OS secret store or environment injection by the deployment manager. Logs must redact secret-like fields.

### 5.2 Determinism

The loader must:
- Resolve the selected configuration file explicitly.
- Reject unknown keys by default, with an explicit compatibility mode only during migrations.
- Validate types, ranges and cross-field constraints.
- Normalize paths without silently creating arbitrary directories.
- Return one immutable validated configuration object.
- Include a configuration schema version.
- Report the source of each effective value without exposing secret contents.

### 5.3 Migration

A configuration migration is a pure, version-to-version transformation. It must not run during ordinary parsing if it could modify user files. Provide a dry-run mode, backup and explicit write operation. Unknown future schema versions must fail safely.

See config.schema.json for the initial machine-readable schema.

## 6. Component contract

Every long-lived subsystem follows the same lifecycle:

NEW → CONFIGURED → STARTING → RUNNING → STOPPING → STOPPED

A component may enter FAILED from any active state. Restart is a new lifecycle attempt with a fresh attempt identifier; it must not silently reuse partially initialized state.

Required operations:
- configure(context): validate and retain dependencies/configuration; no external work.
- start(): acquire resources and become ready; bounded by startup timeout.
- health(): return current state and readiness details without mutating state.
- stop(reason): release resources; safe to call more than once.
- close(): final local cleanup after stop.

Rules:
- Start in topological dependency order.
- Stop in reverse dependency order.
- If startup fails, stop already-started components in reverse order.
- Shutdown must be idempotent and bounded by a deadline.
- A component must not report ready before its required dependencies are ready.
- Optional component failure must not mark the whole application unhealthy unless policy marks it required.
- Component constructors must not perform network calls, load models or open persistent resources.

## 7. Error contract

Errors are structured values with:
- Stable machine-readable code.
- Human-readable message.
- Category such as validation, unavailable, permission, resource, timeout, conflict, internal.
- Retryable boolean.
- Optional component, correlation_id and safe details.
- Original exception retained internally for debugging, never returned verbatim to an untrusted client.

Initial error-code namespace:
- SIFO_CONFIG_INVALID
- SIFO_CONFIG_VERSION_UNSUPPORTED
- SIFO_COMPONENT_DEPENDENCY_MISSING
- SIFO_COMPONENT_START_FAILED
- SIFO_COMPONENT_NOT_READY
- SIFO_RESOURCE_LIMIT_REACHED
- SIFO_OPERATION_TIMEOUT
- SIFO_PERMISSION_DENIED
- SIFO_STORAGE_UNAVAILABLE
- SIFO_INTERNAL_ERROR

Codes are stable API identifiers. Message text may evolve. Never use exception-message parsing as control flow.

## 8. Logging and observability

Use structured logs with at least:
- UTC timestamp.
- Severity.
- Event name.
- Component.
- Process and lifecycle attempt IDs.
- Correlation/request ID when applicable.
- Duration and outcome for completed operations.

Requirements:
- Human-readable console output for local Debian operation.
- Structured JSON mode for services and log collectors.
- Configurable verbosity.
- Secret/token/password redaction before serialization.
- No prompt, full conversation, file content or API key in ordinary operational logs.
- Exceptions include stack traces only in protected diagnostic logs.
- Logging must not block the main inference/request path indefinitely.

Metrics are separate from logs. The initial metric contract includes process RSS, system available memory, CPU time/use, disk free space, active tasks, queue depth, startup duration and shutdown duration. Use platform-appropriate fallbacks and clearly mark unavailable measurements.

## 9. Health contract

Health is divided into:
- Liveness: process/event loop is functioning.
- Readiness: required components have started and the process can accept the relevant class of request.
- Component health: state and dependency status of one component.
- Degraded state: optional capability is unavailable or resource pressure is high, but core service remains operational.

Health responses must not expose secrets, internal filesystem details or sensitive user data. A missing optional neural backend must not make deterministic-only mode fail readiness.

## 10. Resource budget contract

The 2 GB profile applies to total system RAM. The application must not assume the entire memory pool is available to SIFO.

Every resource-consuming operation should declare or receive:
- Estimated and actual memory budget where measurable.
- CPU/worker budget.
- Disk budget.
- Deadline/timeout.
- Concurrency class.
- Cancellation behavior.

Initial policy:
- Core startup must not load neural weights.
- Core startup must not scan or ingest whole datasets.
- Default worker count is conservative and configurable.
- Queues are bounded; overload returns a retryable resource error rather than growing without limit.
- Optional modules are lazy-loaded and may be unloaded when safe.
- Resource checks are advisory unless a hard limit can be enforced by the OS/container.
- Swap/zram is not counted as physical RAM and is not a substitute for capacity planning.

Do not set arbitrary model-size guarantees before measuring the operating system baseline, runtime overhead and target hardware.

## 11. Events and internal messaging

Within one process, components should call typed interfaces for request/response operations. Use an internal event interface only for notifications that do not require an immediate result.

An event envelope includes:
- Event ID.
- Event type and schema version.
- UTC creation time.
- Producer component.
- Correlation ID.
- Payload validated against the event schema.

Rules:
- Events are immutable after publication.
- Consumers must tolerate duplicate delivery if an asynchronous transport is later introduced.
- Event handlers must be bounded and must not block shutdown indefinitely.
- Do not introduce NATS or another message broker in the core MVP without a measured requirement.

## 12. Security baseline

- Bind local development endpoints to loopback by default.
- No unauthenticated non-loopback listener by default.
- Validate all external input at the boundary.
- Use least-privilege filesystem permissions.
- Redact secrets from logs and diagnostics.
- Do not execute shell commands from configuration strings.
- Do not auto-install dependencies or skills at runtime.
- Treat downloaded artifacts and model metadata as untrusted.
- Make network access opt-in for optional components.

## 13. Test strategy

### Unit tests
- Config defaults, precedence, type/range validation and secret redaction.
- Lifecycle transition validity.
- Dependency ordering and reverse-order cleanup.
- Idempotent stop/close.
- Error serialization and retryability.
- Resource budget and bounded queue behavior.

### Integration tests
- Start core with no optional dependencies installed.
- Start with an optional component disabled.
- Simulate a required component startup failure and verify cleanup.
- Simulate optional component failure and verify degraded readiness.
- Send shutdown during startup and during an active operation.
- Verify logs contain correlation IDs but no injected test secrets.

### Contract tests
All components must pass the shared lifecycle, health, error and resource contract suite before integration.

### Resource tests
Record idle and peak RSS/PSS, CPU and disk behavior on documented hardware. Performance claims require repeatable measurements.

## 14. Phase 1 implementation sequence

1. Add packaging metadata and a minimal CLI that prints version/help.
2. Implement configuration schema loading and immutable validated config.
3. Implement error and health contracts.
4. Implement component protocol and lifecycle manager.
5. Implement structured logging and redaction.
6. Implement resource sampling with graceful unsupported-platform behavior.
7. Add integration and contract tests.
8. Run on Debian Testing in a clean environment and record baseline measurements.

Do not implement all engines in this phase.

## 15. Acceptance checklist

- [ ] Minimal package installs in an isolated environment.
- [ ] sifo --help and version output work without optional packages.
- [ ] Invalid/unknown configuration fails with actionable typed errors.
- [ ] Secret values never appear in logs or error responses.
- [ ] Lifecycle ordering and rollback are covered by tests.
- [ ] Shutdown is idempotent and bounded.
- [ ] Liveness/readiness/degraded states are distinguishable.
- [ ] Resource measurements report units and unsupported values explicitly.
- [ ] Core starts without Ollama, model files, GPU libraries, network access or external AI credentials.
- [ ] A documented low-memory baseline is captured.

**Phase 1 status remains “specification ready; implementation pending” until every acceptance item is tested.**
