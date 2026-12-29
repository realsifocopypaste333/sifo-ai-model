# SIFO Skill & Plugin System — Technical Contract

## Purpose

Skills are versioned, typed capability packages invoked by the active SQLite-Git orchestrator. They extend what SIFO can do without embedding every language toolchain or workflow in the core.

## Package layout

A skill repository/package should contain:

```text
skill-id/
  skill.toml
  README.md
  src/
  schemas/
    input.schema.json
    output.schema.json
  tests/
  examples/
  LICENSE
  checksums.txt
```

## Manifest example

```toml
schema_version = 1
id = "sifo.python"
name = "Python Engineering"
version = "1.0.0"
description = "Inspect, format, lint, type-check, test and profile Python projects."
runtime = "python"
entrypoint = "sifo_skill:run"
api_version = "1"

[compatibility]
sifo = ">=0.1,<1.0"
platforms = ["linux"]

[capabilities]
operations = ["inspect", "format", "lint", "typecheck", "test", "profile"]
permissions = ["workspace.read", "workspace.write", "process.exec"]
network = "deny"

[resources]
cpu_seconds = 120
memory_mb = 512
processes = 16
max_output_bytes = 1048576

[dependencies]
system = ["python3"]
optional = ["ruff", "mypy", "pytest"]
```

This is an illustrative contract; the final parser and schema must be versioned and validated before packages are accepted.

## Runtime protocol

- Orchestrator sends a versioned JSON request with task ID, operation, validated arguments, workspace handle, granted capabilities, deadline and cancellation token.
- Skill returns a versioned JSON response with status, structured result, artifact references, diagnostics, metrics and provenance.
- Large inputs/outputs use streamed artifact handles rather than embedding binary payloads in JSON.
- stdout/stderr are logs, not the machine protocol.
- Every invocation records skill ID/version/digest, input hash, granted permissions, exit status, timings and artifact hashes.

## Isolation model

- Run each invocation in a dedicated unprivileged process; use a stronger sandbox/container for untrusted third-party code.
- Workspace is the only writable path by default.
- Network denied unless a narrowly scoped permission is granted.
- Enforce wall-clock timeout, CPU quota, memory cap, process count and output-size cap.
- Never expose host credentials, SSH agent, browser profile, arbitrary home paths or system sockets by default.
- Privileged operations require an explicit approval record and a separate privileged helper; plugins never elevate themselves.

## Registry and trust

Sources: built-in, local path, pinned Git commit/tag, and curated registry. Store immutable source revision and package digest. Verify signatures where present and retain provenance. Untrusted packages enter quarantine. Do not auto-update a skill used by an active task.

## Lifecycle and self-expansion

1. Discover and inspect metadata.
2. Resolve dependencies without executing package code.
3. Stage exact source revision.
4. Validate manifest, license, digest and permissions.
5. Execute tests in sandbox.
6. Evaluate correctness, latency and resource use.
7. Request approval if trust/policy requires it.
8. Activate version and pin it to tasks.
9. Monitor health; quarantine or rollback on failure.
10. Preserve previous known-good version.

SIFO may draft a new skill or patch an existing one, but the draft is not trusted or active until it passes the same lifecycle. A skill cannot change its own permission grants, registry trust policy or approval requirements.

## Initial skill packs

- Git: status, diff, branch/worktree, commit, merge analysis, conflict diagnostics, rollback.
- Python: project inspection, scaffold, format, lint, type-check, test, profile, package.
- C: compile, link, static analysis, unit tests, ABI checks.
- C++: CMake/Meson, compiler diagnostics, sanitizers, tests, profiling.
- Rust: Cargo check/build/test, Clippy, formatting, dependency audit.
- Shell/Linux: safe command execution, system inspection and packaging.
- SQLite/Data: migrations, query plans, integrity checks, import/export.
- Web/API: HTTP, schema validation, OpenAPI and local service integration.
- Quality: regression tests, benchmarks and acceptance gates.
- Docs: API references, architecture docs and release notes.

Language toolchains are optional capabilities detected at runtime; they are not mandatory base dependencies.

## SQLite records

Minimum logical entities: skills, skill_versions, skill_sources, skill_capabilities, skill_dependencies, skill_permissions, skill_installations, skill_health, skill_invocations, skill_reviews, skill_artifacts and skill_events.

Keep mutable runtime state in SQLite. Keep skill source and versioned manifests in Git. Do not commit invocation logs, user data, secrets or model databases.

## Acceptance tests

- Reject invalid manifest, duplicate ID/version and unsupported API version.
- Reject undeclared capability and denied network access.
- Enforce timeout, memory, process and output limits.
- Pin exact skill version for a task despite registry updates.
- Quarantine bad digest, failed tests or repeated crashes.
- Resume task after worker crash without duplicate side effects.
- Roll back to last known-good skill version.
- Verify audit log captures invocation identity, permissions and artifact hashes.
