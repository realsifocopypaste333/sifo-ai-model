# SQLite model-store schema

The canonical tensor store is src/sifo/storage/model_store.py, schema version 1. SQLite stores metadata and independently checksummed compressed BLOB chunks; Git stores code, schema documentation, manifests and workflows. No .data sidecar or second canonical store is required.

Tables:
- model_store_meta(key,value): schema version.
- models(model_id, upstream_name, upstream_revision, license, manifest_json, created_at): provenance.
- tensors(tensor_id, model_id, tensor_name, dtype, shape_json, layer_index, byte_length, chunk_count, sha256): tensor catalog.
- tensor_chunks(tensor_id, chunk_index, raw_size, codec, checksum, payload): ordered chunk bytes and integrity data.

Each chunk is checked against raw size and SHA-256; verify_tensor checks whole-tensor size and digest. Schema changes require versioned transactional migrations. Future quantization must record scheme, block size, scales/zero-points, axis and source provenance.


## Bounded random-access reads

The storage API exposes `read_tensor_range(model_id, tensor_name, offset, length)`.
It scans the small chunk index, fetches only BLOB chunks intersecting the requested
range, verifies each selected chunk checksum, and enforces explicit read-size and
decompression-size limits. This is the storage primitive for the SQLite-backed
virtual GGUF reader; it is not itself a GGUF parser or an Ollama integration.


## Virtual GGUF artifact

A converted GGUF is parsed into its original metadata block and individual tensor
payloads. Metadata is stored as a small SQLite asset; each tensor is stored as a
separate checksummed tensor with its GGML type and dimensions. The original
monolithic GGUF is not retained. `SQLiteVirtualGGUF` rebuilds the header and
tensor descriptors from that metadata and maps file byte ranges to individual
SQLite tensors. The optional read-only FUSE mount presents the reconstructed
`model.gguf` without writing a persistent GGUF export. This bridge is not a native
Ollama backend; stock Ollama can still copy the mounted file into its own model
store.
