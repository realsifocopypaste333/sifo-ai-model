# SIFO Model Package Format and Ollama Compatibility Bridge

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Purpose

SIFO needs its own portable model format and an Ollama-compatible presentation layer. The model itself remains a SIFO model. Ollama is a client/protocol compatibility surface, not the owner or executor of the model.

## Native package: `.sifomodel`

The canonical interchange package is a directory bundle with the `.sifomodel` suffix:

```text
example.sifomodel/
  manifest.json
  tensors/
    shard-00000.sqlite
  integrity/
    SHA256SUMS
```

The current exporter stores both weights and model assets as independently indexed tensor records in the SQLite shard; asset records use the reserved __asset__/ prefix (for example, __asset__/tokenizer.json). The exact asset set is architecture/task-dependent. Future package versions may split large packages across multiple SQLite shards or reference content-addressed chunks already stored in a SIFO federated store. Model weights are not committed to Git.

### Manifest contract

`manifest.json` uses schema `sifo.model-package/v1` and contains:

- immutable SIFO model ID, display name, version and package revision;
- upstream source, immutable source revision, license and provenance;
- architecture family, exact architecture/config ID, task and modalities;
- SIFO Model IR schema and adapter ID/version;
- tensor inventory: names, shapes, dtype, layout, chunk/shard locator, byte count and SHA-256;
- tokenizer/processor/template asset inventory and hashes;
- quantization lineage and source tensor mapping where applicable;
- minimum runtime ABI, required operators, mandatory Vulkan capability requirements and CPU-only hardware-fallback claims and explicit unsupported features;
- resource profile (measured or estimated RAM, VRAM, context/KV budget);
- package integrity inventory and signature metadata where available.

Import is transactional at the model-registry level: stage, validate every manifest path against traversal/symlink attacks, verify sizes/hashes and architecture contract, ingest chunks, verify the stored copy, then publish the model as available. Interrupted imports resume or roll back. A model is never advertised as runnable merely because its package parsed.

### Storage relationship

The `.sifomodel` bundle is a portable interchange/export unit. It is not required to be the live runtime layout. On import, SIFO may distribute tensor chunks across its federated SQLite databases/storage tiers and retain only package provenance plus content hashes. Live tensor reads use independently addressable chunks and bounded caches. 7-Zip may wrap a package for cold transport/backup, but must not become the live random-access tensor engine.

## Ollama bridge: model appears standard to clients

A normal Ollama CLI does not load arbitrary custom tensor formats from disk. It talks to an Ollama HTTP server, and the stock Ollama daemon's model runner is not a pluggable backend for `.sifomodel`. Therefore the supported integration is:

1. SIFO imports and runs `.sifomodel` itself.
2. SIFO starts its own compatibility service, using `sifo ollama-native-serve`.
3. The service implements Ollama-compatible HTTP endpoints and reports SIFO model IDs through `GET /api/tags`.
4. Ollama CLI/apps connect to the SIFO service endpoint. The model appears in `ollama list` and can be selected with `ollama run <name>`.
5. Requests route directly to SIFO Model Council -> mandatory Vulkan runtime when a compatible physical GPU exists (CPU-only hardware fallback otherwise) -> SQLite-Git tensor store.

Example:

```bash
sifo ollama-native-serve --host 127.0.0.1 --port 11435 --backend vulkan
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
```

The port is configurable and separate from the user's existing Ollama service. The bridge does not modify, stop, restart, wrap or proxy to that service. The CLI environment variable selects the server; it does not turn the stock Ollama daemon into a SIFO runtime.

## Two different meanings of "Ollama compatible"

- **Protocol/client compatibility (required):** SIFO speaks Ollama HTTP APIs. The official CLI sees model names and can run them by connecting to SIFO.
- **Native stock Ollama model-file compatibility (not claimed):** placing a `.sifomodel` file in Ollama's model directory or running stock `ollama serve` will not make Ollama execute SIFO tensors. That would require a supported upstream custom runner/plugin interface, which must not be faked by exporting a misleading Modelfile or converting to GGUF and handing execution to llama.cpp.

SIFO may offer an optional export to another format only as an explicit interoperability artifact; it is not the SIFO model and must never be used as the inference path when the user selects a SIFO model.

## Acceptance criteria

- `sifo model-export-sifo --db <store.sqlite3> --model-id <id> --output <name.sifomodel>` exports a package with manifest, tensor inventory, SQLite shard and hashes.
- `sifo model-import-sifo --db <store.sqlite3> --package <path.sifomodel>` validates and ingests without loading the full model into RAM.
- Corrupt hashes, path traversal, unsupported adapters, missing assets and incompatible runtime ABI fail closed.
- `sifo ollama-native-serve` lists the loaded SIFO model through `/api/tags`.
- Official Ollama CLI `list`, `show` and `run` work against the SIFO endpoint for supported operations.
- A real generation trace proves inference is executed by SIFO Vulkan graph (CPU-only hardware fallback only without a compatible physical Vulkan GPU) and SQLite tensor reader.
- No Ollama/llama.cpp inference subprocess is started.
- Existing Ollama installation, model store, service, Vulkan stack and configuration remain untouched.

## Status

Implemented foundations:
- .sifomodel export/import commands with SQLite tensor shards, checksum inventory, safe relative-path validation, bounded tensor-chunk streaming, staging and promotion.
- SIFO-owned Ollama protocol server command `sifo ollama-native-serve`, bound to localhost by default on port 11435. It does not call or modify the stock Ollama daemon.
- Experimental OLMo 3 Stage 4 CPU reference graph with optional Vulkan dense-matmul acceleration; native model chat templates are rendered in a Jinja sandbox.
- CI covers package round trips, corruption rejection, synthetic graph execution and bridge protocol behavior.

Not production-qualified:
- The real pinned OLMo 3 checkpoint has not yet passed logits/prompt-output parity against the official Transformers implementation.
- Vulkan does not yet execute attention, RoPE, RMSNorm or KV cache on-device.
- Streaming currently emits the completed response as one content chunk; cancellation, embeddings, pull/create/delete/copy and other Ollama endpoints remain unfinished.
- Official Ollama CLI end-to-end and real Vulkan hardware coexistence tests remain outstanding.

The bridge is therefore an implemented experimental protocol subset, not a claim of full Ollama compatibility or production-ready OLMo 3 inference.
