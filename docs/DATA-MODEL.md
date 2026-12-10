# SQLite operational data model

The first migration creates:
- `schema_migrations`: applied migration versions.
- `runs`: workflow execution identity, state, timestamps, and metadata.
- `tasks`: task state, dependencies, attempts, outputs, and error records.
- `events`: append-oriented audit/event history.
- `locks`: bounded execution leases for concurrency control.

SQLite uses foreign keys, WAL mode where supported, explicit transactions, and integrity checks. Database files are runtime data and must never be committed. Git remains the source of truth for workflow and policy definitions, not runtime state.
