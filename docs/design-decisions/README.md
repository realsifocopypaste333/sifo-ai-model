# Architecture decision records

This directory records material architectural choices. Each decision should include context, options, trade-offs, consequences and a reconsideration trigger.

## Accepted initial decisions

### ADR-0001: Standalone project boundary

**Decision:** SIFO AI Model is a separate repository and product foundation from sifo-super-chat.

**Reason:** The AI platform must own its runtime, cognitive architecture, memory and model lifecycle without inheriting application-specific assumptions.

### ADR-0002: Native runtime first, compatibility through adapters

**Decision:** Define a SIFO-native runtime and API. Add Ollama-compatible and OpenAI-compatible adapters as separate interfaces.

**Reason:** Compatibility must not become a hard runtime dependency.

### ADR-0003: SQLite for operational memory; Git for selected versioned artifacts

**Decision:** SQLite stores transactional operational state and searchable memory. Git versions reviewed artifacts and source-controlled definitions.

**Reason:** Git history is not a substitute for transactional storage, concurrent updates or indexed retrieval.

### ADR-0004: Separate memory learning from neural training

**Decision:** Memory updates, knowledge ingestion, skill acquisition, incremental statistical learning and neural parameter training are distinct workflows.

**Reason:** They have different compute requirements, failure modes and evaluation criteria.

### ADR-0005: 2 GB is a constrained operating target, not a training promise

**Decision:** Optimize a carefully scoped inference and deterministic-tools profile for a machine with approximately 2 GB total RAM. Heavy training is delegated to an optional worker on stronger hardware.

**Reason:** Model weights, runtime overhead, context and operating-system memory impose real lower bounds.

### ADR-0006: Preserve upstream licenses and provenance

**Decision:** Project code defaults to AGPL-3.0-or-later; docs default to CC BY-SA 4.0. Third-party components retain their own licenses.

**Reason:** Download availability is not equivalent to open licensing or redistribution permission.
