# Model Storage and Packages

## Why SIFO separates model data from source code

SIFO uses different tools for different kinds of information:

- Git versions source code, schemas, policies, model manifests and reproducible engineering history.
- SQLite stores model tensor data, tensor metadata, tokenizer/config/chat-template assets and integrity records.
- The filesystem holds SQLite database files, temporary downloads, logs and user workspaces.

The large model database and model weights should not be committed to Git. A Git repository is the versioned control plane; SQLite is the model-data store.

## Selected model and provenance

The current target is the OLMo 3 1B Stage 4 Instruct checkpoint published as:

`ArchSpace-Collection/OLMo3-1B-stage4-instruct`

The source checkpoint is imported from Safetensors into the SIFO SQLite model store. SIFO records model identity, source revision, tensor metadata and supporting assets. The model's upstream license and provenance remain distinct from the SIFO software license.

The importer is architecture-aware. OLMo 3 must not be routed through the legacy OLMo-1 engine simply because both model names contain “OLMo”.

## SQLite tensor storage

The native store keeps independently addressable tensor records and metadata so the runtime can read only the data it needs. The design favours bounded reads and caches over loading the entire checkpoint into memory at once.

Integrity matters at every stage:
1. Identify the expected model and immutable source revision.
2. Validate model architecture and source assets.
3. Import tensor data into SQLite.
4. Record tensor identity, shape, dtype and integrity metadata.
5. Verify the imported inventory and database integrity.
6. Mark the model available only after verification succeeds.

A failed or incomplete import must not be treated as a runnable model.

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

Use a replacement option only when you intentionally want to replace an existing model identity. Package checksums provide integrity verification; they do not prove who published a package. Publisher signatures and authenticity verification are separate concerns.

## Storage tiers: design direction

The engineering design describes a tiered model store:
- cold archives for backup and transport;
- compressed, independently addressable tensor chunks;
- a SQLite catalog for model/tensor metadata, integrity and cache policy;
- bounded host-memory caches;
- bounded device-memory buffers for active compute.

A 7-Zip archive is suitable for packaging and backup, not as a random-access tensor runtime. It must not be treated as a live database or as a reason to extract the entire model into RAM.

The adaptive tier manager, migration workflow and fully constrained-memory pipeline remain engineering goals unless a specific implementation and test demonstrate otherwise. See [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md).

## Storage hygiene

Do not commit:
- SQLite model databases or runtime state;
- model weights or downloaded release parts;
- virtual environments;
- Hugging Face caches;
- media caches or generated archives;
- credentials, private sessions or logs containing personal data.

For installation download and assembly details, see [Installation and Operations](03-Installation-and-Operations.md). For package/client boundaries, see [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md).
