# Multi-SQLite-Git Federation for SIFO

## Status

This branch introduces the first local federation primitive. It is an
incremental development branch based on `master`; it does not replace the
existing SIFO runtime, OLMo3 adapter, SQLite tensor store or orchestration
engine. The initial implementation is local SQLite-to-SQLite only. MariaDB,
PostgreSQL, remote transport, automatic scheduling and distributed inference
are not implemented by this change.

## Design goal

Keep the small-device path lightweight while allowing SIFO to grow into a
multi-database orchestration system.

- One small registry database records database aliases, canonical local paths
  and logical owners.
- Each database has one logical owner. Other subsystems access it through a
  versioned API or durable event contract instead of writing its tables.
- Databases are grouped by subsystem or bounded responsibility, not created
  per tensor, token, or tiny task.
- Model weights remain in the existing chunked tensor store. The federation
  layer carries metadata and events, not tensor payloads.
- Git versions source, schemas, migrations, manifests, policies and reproducible
  metadata. Live SQLite files, tensor payloads, caches and user sessions stay
  outside Git.

## Initial topology

A small local installation may use only one SQLite database. A larger local
installation can separate ownership domains, for example:

| Database | Owner | Responsibility |
|---|---|---|
| `registry.sqlite3` | federation core | aliases, paths and ownership |
| `orchestration.sqlite3` | scheduler | task state, leases and task events |
| `models.sqlite3` | model store | model manifests and tensor/chunk metadata |
| `storage.sqlite3` | storage manager | chunk locations, integrity and tier metadata |
| `memory.sqlite3` | memory service | sessions, retrieval indexes and memory metadata |
| `telemetry.sqlite3` | telemetry service | metrics, diagnostics and audit projections |

This is a logical example, not a requirement to create six files on every
laptop. Small devices should consolidate low-contention domains where useful.
Do not create one database per tensor or chunk: use the existing tensor/chunk
tables and bounded chunk payloads.

## Event delivery and consistency

The initial `SQLiteGitFederation` API provides:

- `register_database(alias, path, owner=...)`: register a local database and
  initialize namespaced federation metadata.
- `list_databases()`: inspect registered aliases and owners.
- `connect(alias, owner=..., readonly=True)`: open a registered database;
  owner checks are enforced and read-only is the default. Owner metadata is a
  logical integrity boundary inside a trusted SIFO process, not a substitute
  for operating-system permissions or remote authentication.
- `transaction(alias, owner=...)`: open a short owner-checked unit of work
  with automatic commit/rollback.
- `append_event(conn, ...)`: append an outbox event using the caller's existing
  transaction, so a domain write and its event commit or roll back together.
- `publish_event(...)`: convenience method for a standalone event when no
  domain write needs to share the transaction.
- `relay_events(source, target, ...)`: copy outbox events to the target inbox.
- `pending_events(...)` and `acknowledge_event(...)`: consume inbox events.

Delivery is at-least-once. The target inbox deduplicates by immutable
`event_id`. The source outbox is acknowledged only after the target commits.
A crash between those commits can cause a retry, not silent event loss.
Consumers must still be idempotent.

Independent SQLite files do not share one atomic transaction. Multi-database
workflows must use durable state machines/sagas, idempotency keys, retries and
reconciliation. Do not use `ATTACH DATABASE` as a distributed transaction
protocol. Do not claim cross-file ACID.

Event payloads are intentionally bounded (64 KiB by default) and must contain
metadata/references, not model weight bytes, secrets or large user content.

## Resource policy

- SQLite is the default local backend; no database server is required.
- Open connections only for the duration of a unit of work.
- Read-only access is the default.
- Keep per-database connection counts bounded; avoid a permanent connection
  pool for every file on low-RAM devices.
- Configure busy timeouts and WAL/checkpoint policy per database after
  measuring the workload. WAL is not automatically a distributed coordination
  mechanism.
- Keep tensor payloads chunked and demand-loaded through the existing model
  store. The registry and event relay must never materialize a full model.
- Expose database count, open connection count, queue depth, event lag,
  transaction latency, disk I/O and memory usage before tuning concurrency.

## Relationship to 120B+ models

Multiple SQLite files can organize metadata and independently addressable
tensor chunks. They do not reduce the number of operations required to execute
a dense 120B model, nor do they make its weights fit in 4 GB RAM + 4 GB VRAM.
That target needs separate, measured work on extreme quantization, bounded
layer/tensor streaming, KV-cache budgets, sparse execution where supported,
and/or multiple compute nodes. Disk-backed weights can reduce resident memory
but may make token generation extremely slow due to storage bandwidth and
random-read latency.

The federation layer is orchestration/storage infrastructure, not a claim of
120B single-laptop inference support.

## Backend expansion path

1. Stabilize local SQLite ownership, event delivery, crash recovery and tests.
2. Add a storage-backend protocol with capability declarations and common
   conformance tests.
3. Keep SQLite as the zero-server default; add optional MariaDB/PostgreSQL
   adapters only for deployments that need remote multi-user coordination.
4. Add transport authentication, authorization, replay protection and
   backpressure before remote federation.
5. Integrate the event loop with the SIFO task scheduler and resource manager.
6. Build multi-node tensor placement and inference scheduling as a separate
   milestone with correctness and performance benchmarks.

A server backend must remain optional and must not be started on a laptop
automatically. No system service, login hook or autorun is introduced here.

## Validation status

The branch contains unit tests for registration, owner isolation, read-only
access, bounded events, idempotent relay and acknowledgement. These tests have
been added but must pass in CI and on a local clean checkout before this
feature is considered validated. No benchmark or 120B inference result is
claimed.
