# Phase 1 — Deep review and correction record

**Review date:** 2026-12-10  
**Reviewed revision:** d80b8eae3f3560fa08fc2091d16740e680f84630  
**Review scope:** Repository documentation, configuration schema, lifecycle contracts, roadmap consistency and license declarations  
**Implementation status:** Not started; no runtime tests can be claimed

## 1. Findings from the initial review

| Finding | Risk | Resolution |
|---|---|---|
| License declaration said AGPL-3.0-or-later while repository LICENSE was unmodified AGPL version 3 text | Legal metadata inconsistency | Align project declarations to AGPL-3.0-only |
| One allow_network flag mixed outbound network access with listener exposure | Accidental remote exposure or disabled local service | Split outbound permission from server binding and remote-client permission |
| JSON Schema default annotations could be mistaken for applied defaults | Missing configuration values at runtime | Add canonical defaults file and require explicit default materialization |
| Server-only bind fields were mixed into all runtime modes | Invalid or ambiguous configuration | Put listener configuration under runtime.server and require it only in server mode |
| Lifecycle states did not enumerate legal transitions or cleanup after partial startup | Resource leaks and nondeterministic restart behavior | Add transition table, dependency graph validation and rollback order |
| Dependency cycle/missing dependency handling was not explicit | Startup deadlock or partial startup | Validate graph before starting components |
| Shutdown timeout could be interpreted as per-component timeout | Shutdown may exceed service deadline | Define one shared global deadline |
| Resource metrics did not define fallback behavior | Unsupported values might be reported as zero | Define procfs sources and explicit unavailable state |
| Roadmap did not distinguish specification from implementation | False impression of phase progress | Separate specification checkboxes from implementation gates |

## 2. Validation performed

- Confirmed the default branch is master.
- Confirmed the reviewed commit is reachable from master.
- Confirmed the Phase 1 specification, shared contracts and configuration schema are present in the repository tree.
- Parsed config.schema.json as JSON successfully.
- Confirmed the nested configuration objects reject unknown properties.
- Confirmed the repository has no pyproject.toml or source package yet; therefore no Python package build, unit test, type check or runtime test can truthfully be reported.
- Reviewed the license text header and compared it with the SPDX declarations in project documents.
- Checked relative documentation links in the top-level README, specification index and Phase 1 review against the tracked file tree.

## 3. Corrections in this revision

- Standardized the declared software license as AGPL-3.0-only to match the existing LICENSE text.
- Added explicit outbound-network and remote-listener controls.
- Added a canonical defaults file and a safe loopback server example.
- Added mode-dependent server configuration constraints.
- Clarified default materialization, environment scalar parsing and merge precedence.
- Specified async lifecycle methods, legal state transitions, dependency graph validation and cleanup aggregation.
- Defined resource metric sources and unsupported-measurement behavior.
- Updated the roadmap to distinguish specification from implementation.

## 4. Remaining work before Phase 1 can be called verified

- Implement package metadata and CLI.
- Implement config loading, deep merge, default materialization and validation.
- Add automated JSON Schema and cross-field tests.
- Implement component registry and lifecycle manager.
- Implement error/health/logging/resource contracts.
- Add contract, unit and integration tests.
- Run on clean Debian Testing and capture resource measurements.
- Review remote-bind authentication before any non-loopback server mode is released.

## 5. Review conclusion

The initial Phase 1 documents were a useful architecture draft, but were not yet precise enough to implement safely. This revision resolves the documented design ambiguities. It does not establish that runtime code works.

**Current verdict: specification ready for implementation planning; not implemented; not runtime-verified.**
