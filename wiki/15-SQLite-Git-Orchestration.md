# SQLite-Git Orchestration

## Overview

SIFO's SQLite-Git orchestration engine is designed to turn supported repository and database tasks into typed, reviewable actions.

It uses:
- **SQLite** to persist repositories, workflow runs, action plans, task states, results, errors and audit events.
- **Git** to inspect and modify registered Git repositories through a restricted set of operations.
- **A deterministic planner** for a small set of recognised requests without requiring an AI model.
- **An optional model-planning adapter** for requests that need model-generated action plans.

The orchestrator is separate from SIFO's native model inference runtime. A project can use SIFO's native OLMo 3 chat/inference path without depending on the stock Ollama daemon or llama.cpp.

## The execution flow

~~~text
User request
     |
     v
Planner creates typed actions
     |
     v
Validate action names and arguments
     |
     v
Persist run + tasks + audit event in SQLite
     |
     v
Inspect plan and approval requirements
     |
     v
Explicit approval command
     |
     v
Execute only allowlisted Git / read-only SQLite actions
     |
     v
Persist results, errors and final state
~~~

The model does not receive arbitrary shell access. The orchestrator accepts a limited action vocabulary and validates every action before it is stored.

## Implemented action categories

### Repository inspection

- `status` — inspect working-tree status.
- `diff` — inspect unstaged changes.
- `log` — show recent commit summaries.
- `branches` — list local branches.

### Read-only SQLite inspection

- `sqlite_tables` — list user tables and views.
- `sqlite_schema` — inspect a named object's schema.
- `sqlite_select` — run one read-only SELECT/CTE query.

SQLite inspection opens the requested database read-only, enables query-only mode, applies SQLite authorizer restrictions and resource/result limits. Queries must be read-only; write statements and schema modifications are rejected.

### Repository changes

- `create_branch` — create and switch to a new branch.
- `stage` — stage validated repository-relative paths.
- `commit` — create a commit from staged changes.

These write actions are flagged as approval-required. They are executed only through the explicit approval-and-execution path. The orchestrator does not expose arbitrary shell commands, force-push, hard reset, branch deletion, `git clean` or write-capable SQL as model actions.

## Planner modes and an important limitation

The current engine has two planning modes:

1. **Deterministic mode** — works without an AI model for the small set of recognised intents such as status, diff, branches and log.
2. **Optional model-generated mode** — if a model name is explicitly supplied, the current adapter sends the request to an Ollama-compatible endpoint to produce typed actions.

The second mode is a separate legacy integration point. It is **not** required by SIFO's native OLMo 3 inference path, and it should not be described as a fully SIFO-native AI planner yet. Replacing this optional adapter with the native SIFO model executor is a future integration goal.

This distinction matters because SIFO's core native inference independence and the orchestration module's optional planner integration are separate capabilities.

## CLI examples

Register and inspect a repository:

~~~bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
~~~

Create a deterministic read-only plan:

~~~bash
sifo orch plan --repo /path/to/repository --request "check repository status"
sifo orch plan --repo /path/to/repository --request "list branches"
sifo orch plan --repo /path/to/repository --request "show recent log"
~~~

Inspect a run and explicitly approve it:

~~~bash
sifo orch run show <run-id>
sifo orch run approve <run-id>
~~~

The model planner option is separate and currently uses its configured Ollama-compatible endpoint. Do not use that option when your requirement is to avoid Ollama entirely.

## SQLite persistence

The orchestration database defaults to:

`~/.local/share/sifo/orchestration.sqlite3`

It records registered repositories, run plans, task arguments, approval requirements, task states and audit events. This state belongs in the local SIFO data directory, not in Git.

A planned run is persisted before execution. Each task result or error is saved. A failed task marks the run as failed rather than being silently retried.

## Safety properties

- Only declared action names are accepted.
- Arguments are schema-checked and validated.
- Repository paths are repository-relative and checked against traversal.
- Read-only SQLite actions use read-only connections and query restrictions.
- SQLite paths must be explicitly present in the user's request for these actions.
- Mutating Git actions require explicit approval.
- Plans and audit events are stored in SQLite.
- The model cannot request arbitrary shell execution through the action plan.

These controls reduce risk, but they do not replace normal Git backups, code review or operator judgment. Review a plan before approving it.

## Next step: a fully SIFO-native planner

The intended direction is to let a SIFO-managed model generate the same typed plans and submit them to the exact same validator and approval system.

The model would propose; the deterministic policy layer would decide what is allowed; SQLite would persist the plan and audit trail; Git would execute only the explicitly permitted operations after approval.

This keeps AI reasoning separate from authority to act. The orchestration policy remains the gatekeeper even when the planner becomes fully native.

See also:
- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md)
- [Inference and Architecture](05-Inference-and-Architecture.md)
- [SQLite-Git Orchestration implementation note](../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Federated Orchestration and Model Council](../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)

## Answer orchestration is a separate subsystem

Native Chat also uses a Git-versioned answer-strategy catalogue backed by dedicated SQLite tables. It classifies questions (person, place, cause, programming, troubleshooting, how-to, and other families), composes a professional response blueprint from compatible variation dimensions, and records a SHA-256 query fingerprint plus route metadata. This is not the Git-action planner and grants no shell, Git-write, or arbitrary SQL authority. The theoretical composition space exceeds 4.8 billion combinations in the current catalogue; these are generated from dimensions at runtime, not prewritten full answers. See [Answer Orchestration](22-Answer-Orchestration.md) and the [implementation guide](../docs/ANSWER-ORCHESTRATION.md).
