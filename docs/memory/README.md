# Memory and knowledge design

## Goals

Memory must persist beyond a single inference request, remain searchable without loading everything into RAM, and provide enough provenance to distinguish verified facts from hypotheses, model-generated suggestions and stale information.

## Logical domains

| Domain | Typical content | Lifecycle |
|---|---|---|
| Working | Current task state and compact context | Short-lived |
| Episodic | Conversation/task events and outcomes | Retained by policy |
| Semantic | Facts, entities and relationships | Updated with provenance |
| Procedural | Tested workflows and procedures | Versioned and evaluated |
| Decision | Choices, rationale and constraints | Durable, revisable |
| Error | Failures, diagnosis and verified fixes | Retained for prevention |
| Project | Project-specific state and references | Scoped by project |

## Record requirements

A memory record should include a stable ID, domain, content or structured payload, source reference, created/updated timestamps, confidence or verification status, scope, tags and retention policy. Sensitive data should be minimized and access-controlled.

## Retrieval

Use indexed queries and relevance filters to select a small context packet for a model. Apply project, user, time and permission boundaries. A summarizer may compact results, but summaries must retain links to source records.

## Contradictions and corrections

Do not silently overwrite conflicting records. Preserve the competing sources, mark stale or superseded information, and prefer explicit verified corrections. Model output alone is not sufficient evidence for promoting a claim to verified knowledge.

## SQLite and Git roles

SQLite supports transactional updates, indexes, full-text search, locking and backup workflows. Git may version reviewed, human-readable exports such as procedures, skill manifests and curated knowledge snapshots. Do not use Git commits as the primary live memory write path.

## 2 GB constraints

Use pagination, FTS indexes, bounded query results, compact serialization and on-demand embedding/search components. Avoid reading an entire history or dataset into RAM. Embedding generation is optional and must be budgeted; lexical search should remain available.
