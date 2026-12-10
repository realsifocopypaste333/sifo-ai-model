# Phase 1 — Core foundation and technical specification

**Specification:** v1.1  
**Status:** Specification ready for implementation planning; implementation not started  
**Target:** Debian GNU/Linux first; portable Python package  
**Resource target:** constrained operation on a machine with approximately 2 GB total physical RAM

## 1. Scope and exit criteria

This phase defines the runtime-independent foundation used by every future engine. It does not implement neural inference, model management, cognitive planning, persistent memory, skill execution or training.

Phase 1 is complete only after all of the following are implemented and tested:
1. A minimal installable Python package and CLI.
2. Versioned configuration loading, defaults, precedence and validation.
3. Component registration, dependency validation and lifecycle management.
4. Typed errors and safe error serialization.
5. Liveness, readiness and degraded health reporting.
6. Structured logging and tested secret redaction.
7. Resource sampling with explicit unsupported-measurement behavior.
8. Bounded queues, deadlines, cancellation and deterministic shutdown.
9. Unit, integration and contract tests.
10. A documented resource baseline on the target environment.

Documentation or empty directories alone do not complete this phase.

## 2. Non-goals

- No model weights are loaded.
- No external model runtime is required.
- No Ollama service or API key is required.
- No remote network service is required for core startup.
- No long-term memory database schema is frozen.
- No skill or arbitrary shell command is executed.
- No training workload is run.
- No claim is made that every future model or workload fits within 2 GB.

## 3. Package boundary

Target layout; create modules only when implementing the corresponding feature:

~~~text
src/sifo/
  __init__.py
  __main__.py
  bootstrap/
    application.py
    composition.py
  config/
    loader.py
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

The core bootstrap path must not import neural runtimes, GPU libraries, database drivers, skill packages or web frameworks. Optional dependencies are loaded only when the relevant feature is enabled or invoked.

## 4. Configuration contract

### 4.1 Canonical files

- config.schema.json defines the accepted structure and constraints.
- config.defaults.json is the canonical built-in default object.
- config.example.server.json is a safe loopback-only server example.

The loader must not assume that a JSON Schema validator applies default annotations. It must deep-merge explicit defaults itself, then validate the completed configuration. Defaults are not copied into the user's file unless the user explicitly requests a generated config.

The first implementation supports JSON configuration only. YAML/TOML support requires a later explicit decision and dependency review.

### 4.2 Precedence

Lowest to highest:
1. Built-in config.defaults.json.
2. Optional system config file.
3. Optional project/user config file.
4. Explicit environment overrides.
5. Explicit CLI overrides.

Objects are deep-merged; arrays, if introduced later, replace rather than concatenate. Null is a real value and is not treated as “missing”.

### 4.3 File discovery and environment overrides

Initial automatic file discovery is deterministic: load /etc/sifo-ai-model/config.json if present, then $XDG_CONFIG_HOME/sifo-ai-model/config.json (or ~/.config/sifo-ai-model/config.json when XDG_CONFIG_HOME is unset). Do not auto-load a file from the current working directory. A project-specific file is loaded only when explicitly selected with --config PATH. The explicit file is merged after system and user files, before environment and CLI overrides.

Environment key form: SIFO__SECTION__NESTED_KEY, with every path segment normalized to lowercase. For example, SIFO__RUNTIME__SERVER__BIND_HOST targets runtime.server.bind_host.

Examples:
- SIFO__APP__LOG_LEVEL=DEBUG
- SIFO__RUNTIME__ALLOW_OUTBOUND_NETWORK=false
- SIFO__RUNTIME__SERVER__BIND_HOST=127.0.0.1
- SIFO__RESOURCES__MAX_WORKERS=1

Parse booleans, null and numbers as JSON scalar values. Other values remain strings. Reject unknown paths and values that do not match the target type. Environment overrides cannot create arbitrary new configuration keys.

### 4.4 Validation and migration

- Reject unknown keys.
- Validate schema version before applying migrations.
- Reject a schema version newer than the implementation understands.
- Validate types, ranges, enums and cross-field rules.
- Normalize paths only after validation and never create paths as a side effect of parsing.
- Return an immutable validated configuration object.
- Report the origin of each effective setting without exposing secret contents.
- Migrations are explicit, version-to-version transformations with dry-run and backup. Parsing must never silently rewrite user files.

### 4.5 Network semantics

Network controls are deliberately separate:
- allow_outbound_network controls SIFO-initiated outbound network access by optional components.
- runtime.server exists only in server mode.
- allow_remote_clients controls whether the server may bind to a non-loopback address.
- When allow_remote_clients is false, bind_host must be 127.0.0.1 or ::1.
- A non-loopback listener requires allow_remote_clients=true. This flag alone never authorizes release: until the API/security phase implements and tests authentication, authorization, TLS/proxy assumptions and audit behavior, server startup must refuse non-loopback binding.
- Binding to 0.0.0.0 or :: is never an automatic default.

A server listening on loopback is not the same as granting outbound network access.

### 4.6 Resource settings

- max_workers is the maximum concurrent core worker count, not a promise of CPU parallelism.
- queue_capacity is a hard item-count limit; overload must reject or back-pressure work rather than grow memory without bound.
- memory_warning_percent is a warning threshold, not a hard enforcement mechanism.
- memory_budget_mb is an optional soft SIFO process budget. It is not automatically enforced unless a deployment-level cgroup or equivalent limit is configured.
- disk_reserve_mb is the minimum free-disk reserve below which disk-consuming operations should be rejected or paused.
- A profile name selects policy defaults; it must not silently override explicit user settings.

Phase 1 supports only the low profile: one worker and a queue capacity of eight by default. Other profile names are added only when their behavior has been specified and tested. memory_warning_percent is the percentage of total physical RAM in use at which a host-pressure warning is raised. memory_budget_mb, when set, is a separate soft budget for the SIFO process. Exact model fit is decided only by measured peak memory on the target machine.

## 5. Component lifecycle

### 5.1 Lifecycle interface

Use Python standard-library asyncio for bounded asynchronous lifecycle operations:
- configure(context): synchronous, validates dependencies and stores immutable configuration; no I/O or resource acquisition.
- start(): asynchronous; acquires resources and becomes ready.
- health(): synchronous snapshot; must not mutate component state.
- stop(reason, deadline): asynchronous, idempotent cleanup.
- close(): asynchronous final cleanup; safe to call repeatedly.

Constructors must not open files, sockets, databases, load models, spawn processes or contact the network.

Blocking CPU work and blocking I/O must not run on the event loop. Future adapters must use bounded worker processes/threads or native asynchronous I/O as appropriate.

### 5.2 States and legal transitions

~~~text
NEW -> CONFIGURED -> STARTING -> RUNNING -> STOPPING -> STOPPED
                       |            |
                       v            v
                     FAILED <-------
                       |
                       v
                    STOPPING
~~~

Legal transitions:
- NEW -> CONFIGURED or FAILED.
- CONFIGURED -> STARTING or FAILED.
- STARTING -> RUNNING or FAILED.
- RUNNING -> STOPPING or FAILED.
- FAILED -> STOPPING.
- STOPPING -> STOPPED or FAILED.
- STOPPED is terminal. Restart creates a new component instance and lifecycle attempt.

Invalid transitions must return a typed lifecycle error; they must not be silently ignored.

### 5.3 Dependency graph

Before starting anything:
- Reject duplicate component IDs.
- Reject missing required dependencies.
- Detect dependency cycles.
- Validate contract-version compatibility.
- Compute a deterministic topological start order; use stable component-ID ordering to break ties.
- Stop in exact reverse order.

A missing or failed optional dependency degrades or disables only the dependent optional capability. A missing required dependency prevents that component from starting.

### 5.4 Failure and cleanup

If configuration or startup fails:
1. Preserve the original failure as the primary error.
2. Attempt cleanup of the failing component if it may have acquired resources.
3. Stop previously started components in reverse dependency order.
4. Call close for every component whose construction began.
5. Collect cleanup failures as secondary errors; never replace the original cause.
6. Mark readiness false for affected required capabilities.

Normal shutdown uses one global deadline. Each component receives the remaining time; the timeout is not reset for every component. Stop and close are idempotent. A cleanup failure is visible in health/diagnostics.

A restart must not reuse a partially initialized instance.

## 6. Shared error contract

Each error contains:
- Stable code.
- Category: validation, unavailable, permission, resource, timeout, conflict, lifecycle or internal.
- Safe user-facing message.
- Retryable flag.
- Optional component ID and correlation ID.
- Sanitized details.
- Original exception available only to protected internal diagnostics.

Initial codes:
- SIFO_CONFIG_INVALID
- SIFO_CONFIG_VERSION_UNSUPPORTED
- SIFO_COMPONENT_DEPENDENCY_MISSING
- SIFO_COMPONENT_CYCLE
- SIFO_COMPONENT_START_FAILED
- SIFO_COMPONENT_NOT_READY
- SIFO_COMPONENT_INVALID_TRANSITION
- SIFO_RESOURCE_LIMIT_REACHED
- SIFO_QUEUE_FULL
- SIFO_OPERATION_TIMEOUT
- SIFO_PERMISSION_DENIED
- SIFO_STORAGE_UNAVAILABLE
- SIFO_INTERNAL_ERROR

Validation and permission failures are not retryable without changed input or policy. Resource and temporary-unavailable errors may be retryable after backoff. Timeout is retryable only when the operation is known to be safe to retry. Never parse exception-message text to determine control flow.

## 7. Health contract

Health has distinct views:
- Liveness: the process and its control loop are responsive.
- Readiness: required components for the requested service mode are ready.
- Component health: component state, dependency status and last safe error code.
- Degraded: optional capabilities are unavailable or resource pressure is elevated.

A missing optional neural backend must not make deterministic core mode unready. Health responses must not expose secrets, prompts, user content, internal paths or raw exception traces.

## 8. Logging and observability

Use the Python standard logging package for the base implementation. JSON formatting must not require a heavy runtime dependency.

Every operational event should include UTC timestamp, severity, event name, component ID, process/lifecycle attempt ID and correlation ID where available. Completed operations include duration and outcome.

Redaction rules:
- Redact values associated with known secret field names such as token, api_key, password, authorization and secret.
- Never log full prompts, conversations, file contents or credential-bearing URLs by default.
- Test with synthetic secret canaries.
- Do not claim perfect detection of arbitrary secrets embedded in free-form text; prevent such text from being logged in the first place.
- Stack traces are restricted to protected diagnostics and disabled in ordinary client responses.

Metrics are separate from logs. On Debian/Linux, use procfs and standard-library interfaces where possible:
- RSS from /proc/self/status.
- PSS from /proc/self/smaps_rollup when permitted; otherwise report unavailable.
- System memory from /proc/meminfo.
- Disk free space from os.statvfs.
- CPU time from process resource counters; CPU percentage requires interval sampling.
- Queue depth, active tasks and lifecycle timings from SIFO's own counters.

Never report an unavailable metric as zero. Every metric includes units and source. Optional psutil support may be considered later but is not required by the base runtime.

## 9. Resource and overload policy

- Core startup never loads neural weights or scans full datasets.
- Queues are bounded.
- Default worker count is one in the low profile.
- Each operation has a deadline and cancellation policy.
- Resource checks are advisory unless OS/container limits enforce them.
- A cancelled request must not leave untracked background work.
- Swap/zram is a stability aid, not physical RAM.
- If memory or disk pressure exceeds policy, reject/defer optional work before destabilizing the process.

The 2 GB target refers to total system RAM, including the operating system. No model size or throughput guarantee is made before benchmarking.

## 10. Internal events

The initial implementation is in-process only. Prefer typed direct interfaces for request/response operations. Events are for notifications, not hidden RPC.

An event has an ID, type, schema version, UTC creation time, producer, correlation ID and validated immutable payload. Queues must be bounded. Consumers must tolerate duplicate events if a future transport provides at-least-once delivery. Do not add NATS or another broker without a measured need.

## 11. Security baseline

- Loopback-only server binding by default.
- Remote binding disabled unless explicitly enabled; even then, reject startup until the later API/security phase provides tested authentication, authorization and audit controls.
- Outbound network disabled by default.
- No shell execution in core.
- No runtime auto-install of packages or skills.
- Validate external inputs at boundaries.
- Least-privilege file permissions.
- Redact secrets and minimize logs.
- Treat downloaded artifacts and model metadata as untrusted.
- Keep skill execution and model/tool invocation outside this phase.

## 12. Test plan and acceptance gates

### Configuration tests
- Defaults are materialized, not merely documented.
- Precedence and deep-merge behavior are deterministic.
- Null is preserved.
- Unknown keys and unknown environment paths fail.
- Invalid booleans/numbers/types fail.
- Unsupported future schema versions fail.
- Server mode requires server settings.
- Non-loopback bind is rejected unless remote access is explicitly enabled.
- Secret values never appear in diagnostics.

### Lifecycle/contract tests
- Valid and invalid state transitions.
- Duplicate IDs, missing dependencies and cycles rejected before startup.
- Deterministic dependency order and reverse cleanup.
- Required vs optional dependency failures.
- Startup failure preserves primary error and runs cleanup.
- Stop/close idempotency.
- Shared shutdown deadline and timeout behavior.
- Cancellation does not leave untracked tasks.

### Observability/resource tests
- Liveness/readiness/degraded are distinguishable.
- Missing PSS or procfs reports unavailable, not zero.
- RSS/PSS units are correct.
- Queue capacity is enforced.
- Log canary secrets are redacted and user content is not logged.
- Metrics collection failure does not crash core startup.

### Environment tests
- Install and run on a clean Debian Testing environment.
- Core starts without Ollama, model files, GPU libraries, network access or external AI credentials.
- Capture idle and peak RSS/PSS, CPU, disk and latency with hardware/software details.

## 13. Implementation sequence

1. Add package metadata and a minimal CLI.
2. Implement default loading, deep merge and config validation.
3. Implement error, health and resource contracts.
4. Implement component registry, dependency graph and lifecycle manager.
5. Implement structured logging and redaction.
6. Implement Linux resource sampling with portable fallbacks.
7. Add unit, integration and contract tests.
8. Run clean-environment tests and record the baseline.

**Phase status:** specification ready; implementation and acceptance tests pending.
