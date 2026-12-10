# SQLite model-store schema

The canonical tensor store is src/sifo/storage/model_store.py, schema version 1. SQLite stores metadata and independently checksummed compressed BLOB chunks; Git stores code, schema documentation, manifests and workflows. No .data sidecar or second canonical store is required.

Tables:
- model_store_meta(key,value): schema version.
- models(model_id, upstream_name, upstream_revision, license, manifest_json, created_at): provenance.
- tensors(tensor_id, model_id, tensor_name, dtype, shape_json, layer_index, byte_length, chunk_count, sha256): tensor catalog.
- tensor_chunks(tensor_id, chunk_index, raw_size, codec, checksum, payload): ordered chunk bytes and integrity data.

Each chunk is checked against raw size and SHA-256; verify_tensor checks whole-tensor size and digest. Schema changes require versioned transactional migrations. Future quantization must record scheme, block size, scales/zero-points, axis and source provenance.
