# Constrained deployment profile: 2 GB total system RAM

## Objective

Support a useful, carefully scoped SIFO deployment on a machine with approximately 2 GB total RAM. This target applies to the whole operating system and SIFO processes, not 2 GB reserved solely for the model.

## What this profile targets

- Lightweight API and orchestration process.
- SQLite-backed memory and lexical retrieval.
- Deterministic Python tools loaded on demand.
- One carefully selected compact quantized model at a time, only if measured memory fits.
- Small context and bounded concurrency.
- Disk-backed model and knowledge storage.

## What it does not promise

- Training or pretraining a general-purpose LLM.
- Hosting large models.
- Keeping all optional libraries and skills resident.
- High concurrency or large context windows.
- Universal model/runtime compatibility.

## Design requirements

1. Start with a minimal base installation.
2. Measure idle OS memory before setting an application budget.
3. Measure model load peak, inference peak and steady-state memory.
4. Keep optional modules lazy-loaded.
5. Bound request queue length and worker count.
6. Bound context, output tokens and retrieval result count.
7. Use SQLite indexes and pagination rather than loading full corpora.
8. Set graceful resource thresholds and reject workloads that exceed them.
9. Use swap/zram only as a stability aid, not as a substitute for RAM.
10. Record CPU architecture/features, storage, kernel and runtime versions with benchmarks.

## Operating modes

- **Ultra-low:** no neural model loaded; deterministic tools and memory only.
- **Low:** one minimal supported model with strict context and concurrency budgets.
- **Standard:** larger resource envelope on a machine with more RAM.
- **Training worker:** separate machine/process profile with independently declared compute and memory requirements.

## Acceptance test

On a documented 2 GB test machine, run cold start, idle, retrieval, deterministic tasks and repeated inference. Record system memory, SIFO RSS/PSS, model footprint, peak memory, latency, CPU and swap activity. The profile passes only for the explicitly named model/backend and workload tested.
