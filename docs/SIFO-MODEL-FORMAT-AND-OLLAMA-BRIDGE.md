# SIFO Model Package Format and Ollama Compatibility Bridge

## Purpose

SIFO needs its own portable model format and an Ollama-compatible presentation layer. The model itself remains a SIFO model. Ollama is a client/protocol compatibility surface, not the owner or executor of the model.

## Native package: `.sifomodel`

The canonical interchange package is a directory bundle with the `.sifomodel` suffix:

```text
example.sifomodel/
  manifest.json
  tensors/
    shard-00000.sqlite
    shard-00001.sqlite
  assets/
    tokenizer.json
    tokenizer_config.json
    special_tokens_map.json
    chat_template.jinja
    processor/
  integrity/
    SHA256SUMS
```

The exact set of assets is architecture/task-dependent. A manifest may instead reference content-addressed chunks already stored in a SIFO federated store. Model weights are not committed to Git.

### Manifest contract

`manifest.json` uses schema `sifo.model-package/v1` and contains:

- immutable SIFO model ID, display name, version and package revision;
- upstream source, immutable source revision, license and provenance;
- architecture family, exact architecture/config ID, task and modalities;
- SIFO Model IR schema and adapter ID/version;
- tensor inventory: names, shapes, dtype, layout, chunk/shard locator, byte count and SHA-256;
- tokenizer/processor/template asset inventory and hashes;
- quantization lineage and source tensor mapping where applicable;
- minimum runtime ABI, required operators, CPU/Vulkan capability claims and explicit unsupported features;
- resource profile (measured or estimated RAM, VRAM, context/KV budget);
- package integrity inventory and signature metadata where available.

Import is transactional at the model-registry level: stage, validate every manifest path against traversal/symlink attacks, verify sizes/hashes and architecture contract, ingest chunks, verify the stored copy, then publish the model as available. Interrupted imports resume or roll back. A model is never advertised as runnable merely because its package parsed.

### Storage relationship

The `.sifomodel` bundle is a portable interchange/export unit. It is not required to be the live runtime layout. On import, SIFO may distribute tensor chunks across its federated SQLite databases/storage tiers and retain only package provenance plus content hashes. Live tensor reads use independently addressable chunks and bounded caches. 7-Zip may wrap a package for cold transport/backup, but must not become the live random-access tensor engine.

## Ollama bridge: model appears standard to clients

A normal Ollama CLI does not load arbitrary custom tensor formats from disk. It talks to an Ollama HTTP server, and the stock Ollama daemon's model runner is not a pluggable backend for `.sifomodel`. Therefore the supported integration is:

1. SIFO imports and runs `.sifomodel` itself.
2. SIFO starts its own compatibility service, e.g. `sifo-ollama serve`.
3. The service implements Ollama-compatible HTTP endpoints and reports SIFO model IDs through `GET /api/tags`.
4. Ollama CLI/apps connect to the SIFO service endpoint. The model appears in `ollama list` and can be selected with `ollama run <name>`.
5. Requests route directly to SIFO Model Council -> SIFO native CPU/Vulkan runtime -> SQLite-Git tensor store.

Example:

```bash
sifo-ollama serve --host 127.0.0.1 --port 11435
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
```

The port is configurable and separate from the user's existing Ollama service. The bridge does not modify, stop, restart, wrap or proxy to that service. The CLI environment variable selects the server; it does not turn the stock Ollama daemon into a SIFO runtime.

## Two different meanings of "Ollama compatible"

- **Protocol/client compatibility (required):** SIFO speaks Ollama HTTP APIs. The official CLI sees model names and can run them by connecting to SIFO.
- **Native stock Ollama model-file compatibility (not claimed):** placing a `.sifomodel` file in Ollama's model directory or running stock `ollama serve` will not make Ollama execute SIFO tensors. That would require a supported upstream custom runner/plugin interface, which must not be faked by exporting a misleading Modelfile or converting to GGUF and handing execution to llama.cpp.

SIFO may offer an optional export to another format only as an explicit interoperability artifact; it is not the SIFO model and must never be used as the inference path when the user selects a SIFO model.

## Acceptance criteria

- `sifo model export --format sifomodel` creates a deterministic package with manifest, tensor inventory, assets and hashes.
- `sifo model import <path.sifomodel>` validates and ingests without loading the full model into RAM.
- Corrupt hashes, path traversal, unsupported adapters, missing assets and incompatible runtime ABI fail closed.
- `sifo-ollama serve` lists imported SIFO models through `/api/tags`.
- Official Ollama CLI `list`, `show` and `run` work against the SIFO endpoint for supported operations.
- A real generation trace proves inference is executed by SIFO native CPU/Vulkan graph and SQLite tensor reader.
- No Ollama/llama.cpp inference subprocess is started.
- Existing Ollama installation, model store, service, Vulkan stack and configuration remain untouched.

## Status

This document defines the format and bridge contract. It does not claim that package import/export or the bridge server are already fully implemented. The SIFO adapter registry is only an initial foundation; model-family importers, native graphs and Ollama endpoint handlers must be implemented and verified before release.
