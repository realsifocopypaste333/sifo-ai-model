# SQLite data model

The operational database and model tensor database may be separate SQLite files so model I/O does not contend with orchestration writes.

## Operational database

- `schema_migrations`: applied migration versions.
- `runs`: workflow execution identity, state, timestamps, metadata.
- `tasks`: task state, dependencies, attempts, outputs, errors.
- `events`: append-oriented audit/event history.
- `locks`: bounded execution leases.

## Model database

The model database is the canonical local store for imported pretrained tensors.

- `models`: upstream name/revision, license, manifest, tokenizer/config references.
- `tensors`: tensor name, dtype, shape, layer index, byte length, chunk count, full checksum.
- `tensor_chunks`: ordered BLOB chunks, raw size, codec, per-chunk checksum.
- `model_store_meta`: model-store schema version.

The initial implementation is in `src/sifo/storage/model_store.py`. It supports model registration, streamed tensor insertion, independently compressed/checksummed chunks, ordered chunk reads, reconstruction, and integrity verification.

## Storage rules

- Use foreign keys, WAL, bounded transactions, and integrity checks.
- Keep model databases, checkpoint staging files, caches, and generated artifacts outside Git.
- Git tracks source, migrations, model manifests, pinned revisions, and reproducible workflows.
- Quantization metadata must be explicit and reversible enough to decode the selected storage representation; never silently relabel quantized bytes as the original dtype.
- SQLite is storage only. A compute adapter must consume chunks and execute the model; BLOB storage alone is not out-of-core inference.
