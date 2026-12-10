# SQLite-Git Orchestration Engine

## What this is

SIFO is a model-guided orchestration system, not a renamed OLMo checkpoint.
OLMo proposes typed plans; SQLite persists repositories, plans, task states,
results and audit events; Git performs a narrow set of operations inside
registered repositories. The model never receives shell access. The same planner can propose read-only SQLite inspection with an explicit database path in the request, for example: list tables in /srv/app/data.sqlite3 or run SELECT id,name FROM users LIMIT 10 in /srv/app/data.sqlite3.

Git actions: status, diff, log, branches, create_branch, stage, commit. SQLite actions: sqlite_tables, sqlite_schema, sqlite_select. SQLite actions open the named database in read-only mode, allow only SELECT/read operations through SQLite's authorizer, and cap results at 200 rows.
Mutations require a separate explicit approval command. No arbitrary shell, force-push, hard reset, branch deletion, git clean, or write-capable SQL. SQLite queries are restricted to one SELECT/CTE statement and SQLite's authorizer rejects writes and schema changes.

## CLI

```bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
sifo orch plan --repo /path/to/repository --request "list branches"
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

## Fine-tuning experiment

A starter LoRA training script is available at training/train_lora.py:

```bash
pip install -e '.[training]'
python training/train_lora.py --revision <40-character-base-model-commit-sha>
```

It requires an immutable base revision and writes a PEFT adapter plus a
dataset-hash/training manifest. This is an experiment pipeline, not a claim
that an adapter has already been trained or that the adapter is loadable by
the installed Ollama build. Ollama Vulkan is not used for PyTorch training.


After the GGUF conversion step documented in `docs/models/OLMO3-1B-OLLAMA.md`, use the generated local model as the planner:

```bash
sifo orch plan \
  --repo /path/to/repository \
  --request "cek status repository dan tampilkan branch" \
  --model sifo-sqlite-git-orchestrator
```

The model only proposes typed actions. Inspect the stored plan with `sifo orch run show <run-id>`; execute it only with the explicit approval command. The Ollama system prompt is a packaging-time instruction profile, not a fine-tuned adapter.
