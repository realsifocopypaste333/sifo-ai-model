# SQLite-Git Orchestration Engine

## What this is

SIFO is a model-guided orchestration system, not a renamed OLMo checkpoint.
OLMo proposes typed plans; SQLite persists repositories, plans, task states,
results and audit events; Git performs a narrow set of operations inside
registered repositories. The model never receives shell access.

Supported actions: status, diff, log, branches, create_branch, stage, commit.
Mutations require a separate explicit approval command. No arbitrary shell,
force-push, hard reset, branch deletion, git clean, or model-supplied SQL.

## CLI

```bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
sifo orch plan --repo /path/to/repository --request "cek status repo"
sifo orch plan --repo /path/to/repository --request "buat branch feature/sqlite" --model <ollama-model>
sifo orch run show <run-id>
sifo orch run approve <run-id>
```

Default operational database: ~/.local/share/sifo/orchestration.sqlite3.
Override it with --db. This is runtime state and must remain outside Git.

## Security and state

Planner JSON is schema-checked and action-validated. Stage paths are
repository-relative and checked against traversal and symlink escape. Writes
are recorded as approval-required. Plans are persisted before execution.
Each task result/error is written to SQLite. Failed tasks mark the run failed;
they are not silently retried. The local Ollama HTTP API is only read; SIFO
does not install, restart, or reconfigure Ollama or Vulkan.

## Specializing the model

training/sqlite_git_orchestration.jsonl is a seed corpus, not a trained
adapter. Expand it with reviewed workflows and held-out evaluations before
fine-tuning. The deterministic validator and execution policy remain
authoritative after fine-tuning. The 2 GB RAM + 2 GB VRAM target is an
inference benchmark target, not a promise that backpropagation or LoRA
training fits. Training needs a separately provisioned machine and pinned,
reproducible dependencies.

## Honest status

This adds the orchestration subsystem and a starter planner corpus. It does
not claim that OLMo 3 has been fine-tuned, that its SQLite/Vulkan inference
runtime is complete, or that end-to-end model generation is working. The
existing checkpoint importer/exporter remains a separate pipeline.
