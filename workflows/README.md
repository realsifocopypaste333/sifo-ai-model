# Workflows

Place declarative workflow definitions here. Definitions are versioned by Git; executions and runtime state are stored in SQLite.

Each workflow must declare an identifier, version, inputs, task graph, required tool permissions, timeouts, retry limits, and verification steps. Do not put secrets or machine-specific absolute paths in committed workflows.

## SQLite-Git Answer Orchestration

**sqlite-git-answer-orchestration.json** defines Native Chat intent routing, professional blueprint composition, privacy-minimised SQLite route records, optional knowledge retrieval, and native inference. It is separate from the Git-action planner and grants no shell or repository-write authority.


The answer-orchestration workflow is an evidence-management plan rather than an action-execution graph: local memory first, conditional sanitised public search, at most two bounded page reads when snippets are weak, native inference with explicit evidence limits, and optional explicit feedback. Its current definition is **sqlite-git-answer-orchestration.json** (version 3). Raw questions are not written to coordinator route audits, feedback does not train the model, and only reviewed QA examples can be exported for training.
Workflow version 3 also records a scenario ID and staged blueprint in the SQLite route, attaches an evidence-quality contract before inference, and aggregates feedback by variation for human review. The quality contract is an inference-time instruction, not a deterministic post-generation verifier.
