# Dynamic skill ecosystem

## Purpose

Skills extend SIFO with discoverable, testable and versioned capabilities. A skill may provide instructions, deterministic code, API bindings, data transformations or a bounded workflow.

## Minimum manifest

A skill manifest should declare:

- Unique name and version.
- Summary and supported SIFO API version.
- Entrypoint and input/output schema.
- Dependencies and platform requirements.
- Permissions: filesystem paths, network destinations, subprocesses and resource limits.
- License and provenance.
- Tests and expected behavior.
- Author/maintainer and integrity metadata.

## Lifecycle

Discover → inspect metadata → review source and license → install in isolated location → resolve dependencies → validate manifest → run tests in sandbox → grant explicit permissions → activate → monitor → update or roll back → uninstall.

Discovery or installation must not automatically authorize execution.

## Security model

Default deny. Grant only the minimum permissions required. Network access should be destination-scoped. Filesystem access should be path-scoped. Subprocess execution should be disabled unless explicitly required and sandboxed. Apply timeouts, memory limits, output limits and audit records.

## Compatibility

Skills declare the API and capability versions they require. SIFO should reject incompatible skills with a clear explanation rather than silently running them with altered semantics.
