# Model Storage and Packages

## The principle: SQLite is part of the model platform

In SIFO, SQLite is not limited to chat history, settings or logs. The model store uses SQLite to hold the selected model's tensor data, tensor metadata, tokenizer/configuration/chat-template assets and integrity records.

This makes SQLite part of SIFO's model-data foundation. It gives the platform a structured place to identify, verify and access model data through SIFO's own runtime.

SQLite does not perform neural-network mathematics. SIFO's native runtime performs the computation; the database supplies the model data.

## Why keep model data out of Git?

Git is excellent for versioning source code, schemas, manifests, policies and workflows. Large model weights and frequently updated runtime databases are a different kind of data.

SIFO deliberately separates the responsibilities:

- **Git:** source code, schemas, model manifests, policies and reproducible engineering history.
- **SQLite:** model tensors/chunks, metadata, tokenizer/configuration assets and integrity records.
- **Filesystem:** database files, temporary downloads, logs, media caches and user workspaces.

This SQLite-Git split keeps the model store structured while preserving a reviewable history of the software and its rules.

## Selected model and provenance

> **Licensing:** model/checkpoint terms are separate from SIFO's AGPL software license. Review the [Licenses and Third-Party Notices](21-Licenses-and-Third-Party-Notices.md) register before importing, packaging, or redistributing a model.

The current target is the **OLMo 3 1B Stage 4 Instruct** checkpoint published as:

`ArchSpace-Collection/OLMo3-1B-stage4-instruct`

The current reference importer reads the checkpoint's Safetensors assets and stores the model in the SIFO SQLite store. SIFO records model identity, source revision, tensor metadata and supporting assets. The model's upstream license and provenance remain distinct from the SIFO software license.

The importer and runtime are architecture-aware. OLMo 3 must not be routed through the legacy OLMo-1 engine simply because both model names contain “OLMo”.

## Bounded tensor access

The SQLite model store divides tensor payloads into independently addressable chunks. The native OLMo 3 runtime can:
- inspect tensor metadata before reading payloads;
- stream verified chunks from SQLite;
- fetch embedding rows and selected matrix regions;
- process large projection matrices in bounded row tiles;
- use a byte-bounded cache for the tensors that are useful to keep nearby.

This is an out-of-core storage design: it aims to avoid requiring an eager full-model copy in RAM. It does not remove the memory needed for activations, attention workspaces, KV cache, SQLite page cache or GPU buffers. Actual requirements must still be measured on target hardware.

## Integrity lifecycle

A supported model must not be advertised as runnable merely because its files exist. The intended validation sequence is:

1. Identify the model and its immutable source revision.
2. Validate architecture, configuration, tokenizer and source assets.
3. Import tensor data into SQLite.
4. Record tensor identity, shape, dtype, byte lengths and hashes.
5. Verify the stored inventory and database integrity.
6. Validate that a matching native execution adapter exists.
7. Mark the model available only after the applicable checks succeed.

A failed or incomplete import must fail closed.

## Portable `.sifomodel` packages

SIFO has an initial directory-based portable package format:

~~~text
example.sifomodel/
  manifest.json
  tensors/
    shard-00000.sqlite
  integrity/
    SHA256SUMS
~~~

The manifest describes model identity, upstream provenance, architecture, adapter/runtime requirements, tensor inventory, hashes, assets and declared capabilities. The SQLite shard contains indexed tensor records and model assets.

The package is an interchange/export format. It is not required to be the live layout of every SIFO installation. On import, SIFO validates package paths, hashes, inventory and architecture requirements before making the model available.

Example export:

~~~bash
sifo model-export-sifo \
  --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --output ./olmo3-stage4.sifomodel
~~~

Example import:

~~~bash
sifo model-import-sifo \
  --db ~/.local/share/sifo/models/imported.sqlite3 \
  --package ./olmo3-stage4.sifomodel
~~~

Checksums provide integrity verification; they do not prove who published a package. Publisher signatures and authenticity verification are separate concerns.

## The future: one model lifecycle for many model families

The Universal Model Factory design aims to make different supported models follow a common process: inspect source and license, select an importer, map tensors and assets, generate a versioned manifest, store and verify data in SQLite, select a compatible native architecture adapter, and validate its outputs.

Potential future source formats and model families are design targets, not a statement that every format can currently be imported. Each architecture needs its own tokenizer/processor integration, graph and operator support, parity tests and hardware qualification.

See [Why SIFO Is Different](14-Why-SIFO-Is-Different.md) and [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md).

## Storage hygiene

Do not commit SQLite model databases, model weights, downloaded release parts, virtual environments, model caches, secrets or private sessions. See [Installation and Operations](03-Installation-and-Operations.md) and [Security and Privacy](08-Security-and-Privacy.md).
