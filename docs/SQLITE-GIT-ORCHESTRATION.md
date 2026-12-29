# SQLite-Git Orchestration Engine

## Overview

SIFO's SQLite-Git orchestration engine turns supported repository and database tasks into typed, reviewable actions. It is a separate subsystem from SIFO-native model inference.

The engine uses:
- **SQLite** to persist registered repositories, workflow runs, action plans, task states, results, errors and audit events.
- **Git** to inspect and modify registered repositories through a restricted action set.
- **A deterministic planner** for a small set of recognized requests without requiring an AI model.
- **An optional model-planning adapter** for requests that require model-generated typed plans.

SIFO's native OLMo 3 inference path does not require the stock Ollama daemon or llama.cpp. The optional model-planning adapter described below is a separate integration and currently uses an Ollama-compatible endpoint when explicitly selected.

## Execution flow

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

- \`status\` — inspect working-tree status.
- \`diff\` — inspect unstaged changes.
- \`log\` — show recent commit summaries.
- \`branches\` — list local branches.

### Read-only SQLite inspection

- \`sqlite_tables\` — list user tables and views.
- \`sqlite_schema\` — inspect a named object's schema.
- \`sqlite_select\` — run one read-only SELECT/CTE query.

SQLite inspection opens the requested database read-only, enables query-only mode, applies SQLite authorizer restrictions and resource/result limits. Queries must be read-only; write statements and schema modifications are rejected.

### Repository changes

- \`create_branch\` — create and switch to a new branch.
- \`stage\` — stage validated repository-relative paths.
- \`commit\` — create a commit from staged changes.

These write actions are marked approval-required and run only through the explicit approval-and-execution path. The orchestrator does not expose arbitrary shell commands, force-push, hard reset, branch deletion, \`git clean\`, or write-capable SQL as model actions.

## Planner modes

1. **Deterministic mode** works without an AI model for a small set of recognized intents, such as status, diff, branches and log.
2. **Optional model-generated mode** is selected explicitly by supplying a model to the planning command. The current adapter sends the request to a configured Ollama-compatible endpoint to produce typed actions.

The second mode is a separate integration point. It is not required by SIFO-native OLMo 3 inference and must not be described as a fully SIFO-native planner. Replacing this adapter with the native SIFO model executor is a future integration goal.

## CLI examples

Register and inspect a repository:

~~~bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
~~~

Create a deterministic plan:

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

The optional model planner uses its separately configured Ollama-compatible endpoint. Do not select that mode when the requirement is to avoid Ollama entirely.

## SQLite persistence

The default orchestration database is:

~~~text
~/.local/share/sifo/orchestration.sqlite3
~~~

It records registered repositories, run plans, task arguments, approval requirements, task states and audit events. This is local runtime state and must remain outside Git.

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

These controls reduce risk but do not replace Git backups, code review or operator judgment. Review a plan before approving it.

## Fine-tuning and training notes

A seed corpus or training script is not evidence that the current OLMo 3 model has been fine-tuned or that a resulting adapter is loaded by the native runtime. Treat training experiments as separate workflows with pinned inputs, reproducible dependencies, dataset hashes, and explicit evaluation.

A low-memory inference target is not a promise that backpropagation or LoRA training fits on the same machine. Training needs separately provisioned hardware and a tested environment.

## Honest implementation status

The current repository includes the SQLite-Git orchestration subsystem, deterministic planning for a limited set of intents, typed action validation, explicit approval for write operations, and persistent run/task/audit records.

The optional model-generated planner currently uses an Ollama-compatible endpoint when explicitly selected. It is not yet a fully SIFO-native model planner. This status is separate from native OLMo 3 inference, which has its own SQLite-backed CPU execution path.

The complete federated database/repository coordinator and production Model Council described in future architecture documents are not implemented as a complete production subsystem.

## Answer orchestration for Native Chat

The repository also contains a separate SQLite-backed answer orchestrator. It classifies user questions into response families (person, place, cause, programming, troubleshooting, how-to, comparison, recommendation, definition, summary, analysis, mathematics, translation, writing, creative, and general factual), then composes a versioned response blueprint.

This answer subsystem is not the Git-action planner above. It does not create Git actions or execute shell commands. Git versions the strategy catalogue and response rules; SQLite stores the selected family, variation choices, confidence estimate, and route audit in the same local orchestration database using dedicated answer-prefixed tables. Raw question text is not written to route events; only a SHA-256 fingerprint is stored.

The response catalogue is compositional rather than a directory of prewritten answers. Compatible axes such as depth, audience, tone, structure, examples, evidence style, reasoning lens, opening, ending, interaction, and language register create a theoretical design space exceeding 4.8 billion combinations in this version. This is an upper bound, not billions of hand-authored or individually validated templates. The router constrains options to the question family and the user's request.

Native Chat receives the selected blueprint before inference. Saved Wiki/Wikipedia and document references continue to come from the separate Knowledge Memory retrieval feature; answer routing and source retrieval complement each other.

The route summary is available through the local read-only endpoint `GET /api/answer-orchestration`. See [SIFO Answer Orchestration](ANSWER-ORCHESTRATION.md) for the taxonomy, SQLite schema, variation design, privacy model, and limitations.


## Main answer coordinator: plan, retrieve, research, evaluate

The existing Git-action planner and the Native Chat answer coordinator have different responsibilities. The Git-action planner proposes typed repository/database actions and gates writes through explicit approval. The answer coordinator manages the reasoning workflow for a normal chat response; it does not execute repository actions.

The answer coordinator composes:
- the Git-versioned Answer Orchestrator for question family, answer structure and response variations;
- local SQLite Knowledge Memory as the first evidence source, respecting the user's reviewed-only preference;
- the existing public-search adapters when current information is needed, external evidence is requested, or local coverage is weak;
- the existing public-page reader for at most two bounded page extracts when snippets are insufficient;
- Native OLMo 3 inference with a bounded, explicitly untrusted evidence block;
- SQLite route/research audit and explicit user feedback.

Automatic search is conditional. The coordinator makes at most one search query per turn by default; person/place requests can query Wikipedia and the web index in parallel. It retains at most six web results and five local references. Original-page reads are limited to two pages, 1 MB per page, and a five-second timeout. Code and troubleshooting queries remain local unless the user asks for fresh external documentation; credential-like requests are not sent to public search. Search snippets are never represented as fully read or verified pages.

The coordinator records route IDs, a SHA-256 question fingerprint, search decisions, evidence coverage, page-read counts, feedback outcomes, latency and policy version. It does not store raw question text in the coordinator audit. Feedback signals can nominate a question family for human review, but they do not automatically rewrite the catalogue or retrain the model.

A route failure, missing search provider, or page-read failure does not block native inference. The model receives instructions to disclose the evidence gap, use supported facts only, and ask for clarification when the missing evidence is essential. Evidence coverage is a lexical routing heuristic, not a calibrated truth score. See [Answer Orchestration](ANSWER-ORCHESTRATION.md) and [the reviewed learning pipeline](LEARNING-PIPELINE.md).
