# System architecture

## 1. High-level flow

```text
Client / CLI / API
       |
SIFO Native API + Compatibility Adapters
       |
Request Validation / Auth / Rate Limits
       |
Cognitive Engine
  | intent and risk classification
  | context and resource budgeting
  | task graph and planning
  | capability routing
  | execution and verification
  |
  +---- Deterministic Python Intelligence
  |       rules, retrieval, math, code tools
  |       structured workflows and validators
  |
  +---- Skill Runtime
  |       manifests, permissions, sandbox
  |
  +---- Neural Engine
          backend abstraction, tokenizer
          model lifecycle, inference, state
       |
Memory / Knowledge / Model Registry / Audit
       |
Resource Manager / Observability
```

This is a logical architecture. It does not imply that every component is implemented or should run as a separate process.

## 2. Cognitive engine

Responsibilities:

- Parse request intent and constraints.
- Classify risk and required confidence.
- Build a bounded context packet from memory and knowledge.
- Decompose complex requests into tasks with dependencies.
- Select deterministic tools, skills or neural inference.
- Enforce time, token, memory and concurrency budgets.
- Verify outputs against task-specific acceptance criteria.
- Return results with uncertainty and provenance where appropriate.

The cognitive engine must not silently convert untrusted model output into privileged operations.

## 3. Neural engine

Responsibilities:

- Backend and architecture registry.
- Model and tokenizer metadata.
- Load/unload lifecycle and bounded concurrency.
- Inference streaming, cancellation and timeouts.
- Recurrent state or attention/KV cache management, as appropriate to the architecture.
- Quantization and adapter interfaces where supported.
- Hardware capability detection and safe fallback.

The neural engine abstracts backends; it does not assume every runtime supports every model format or architecture.

## 4. Python intelligence engine

A deterministic capability layer for tasks where algorithms and explicit rules are more reliable than generation.

Potential modules include:

- Rule engine and schema validation.
- Search and retrieval.
- Math and symbolic operations.
- Graph and planning algorithms.
- Code parsing, static analysis and test execution.
- Statistical classifiers and online learning.
- Workflow orchestration and result verification.

Optional libraries should be loaded only when required. Library selection must consider license, maintenance, security and memory overhead.

## 5. Memory and knowledge

Use SQLite for operational, transactional records and indexes. Separate logical stores/tables or databases by lifecycle and access pattern where needed, but do not fragment data without a clear reason.

Potential memory domains:

- Working context.
- Episodic events and conversations.
- Semantic facts and references.
- Procedural knowledge and learned workflows.
- Decisions, errors and outcomes.
- Project-specific state and preferences.

Records should carry source, timestamp, confidence, scope and lifecycle metadata. Contradictory facts must be retained or reconciled transparently, not silently overwritten.

Git may version selected text artifacts, skill definitions and reviewed knowledge snapshots. It is not the live transaction engine.

## 6. Skill runtime

A skill consists of a manifest, instructions, implementation or tool binding, schemas, dependencies, permission declarations, tests, version and license metadata. Discovery does not grant execution permission. Installation and execution are separate controlled steps.

## 7. Learning and model factory

Learning workflows are separate from serving. They use versioned datasets, explicit training configuration, evaluation gates and rollback. The model factory validates architecture and tooling support before conversion or quantization. GGUF is produced only for architectures supported by the selected converter and runtime.

## 8. Resource manager

Track and enforce:

- Process and system memory.
- CPU utilization and worker counts.
- Disk capacity and I/O pressure.
- Model size, load time and active state.
- Context length, batch size and concurrency.
- Task deadlines and cancellation.

## 9. Trust boundaries

Treat network content, downloaded models, datasets, user-provided files, skill packages and model-generated text as untrusted inputs. Validate and sandbox them. Secrets are never stored in prompts, logs, test fixtures or repository content.
