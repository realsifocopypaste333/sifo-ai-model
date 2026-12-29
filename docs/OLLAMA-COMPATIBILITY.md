# SIFO Ollama-Compatible Server — Drop-in Client Interface

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Goal

SIFO must provide a native `.sifomodel` package and behave like an Ollama server to Ollama clients while remaining a completely independent inference engine. See [SIFO Model Format and Ollama Bridge](SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md) for the package contract and the distinction between protocol compatibility and stock Ollama's internal model format.

The Ollama CLI and compatible applications speak the Ollama HTTP protocol to SIFO's bridge service (using `sifo ollama-native-serve`). SIFO lists `.sifomodel` imports as Ollama-compatible model names and executes requests through its own native CPU/Vulkan runtime, reading model tensors from its SQLite-Git model store. Stock Ollama itself does not natively understand `.sifomodel` files; clients must point to the SIFO bridge endpoint. It does not launch, call, proxy to, or depend on the Ollama daemon or llama.cpp.

**Compatibility is at the client/protocol boundary only.** The internal model runtime, scheduler, memory manager, model storage and plugin orchestration remain SIFO-owned.

## User experience

Once SIFO is running on its configured compatibility address, users can point the normal Ollama CLI at it without changing their normal workflow:

```bash
OLLAMA_HOST=http://127.0.0.1:<sifo-port> ollama list
OLLAMA_HOST=http://127.0.0.1:<sifo-port> ollama run <sifo-model-name>
```

The current experimental CLI defaults to port `11435` and binds to `127.0.0.1`; both are configurable. The implementation must document persistent shell configuration and application-specific endpoint settings. The existing Ollama server can remain installed and running on its own port.

The model is listed by the connected SIFO bridge, not by an unrelated stock Ollama daemon. The SIFO bridge must be running for these commands to use SIFO models. This is not a claim that every Ollama command is already supported. Compatibility must be implemented and verified endpoint by endpoint.

## Server requirements

- Configurable bind address and port; default must avoid taking over the standard Ollama port so both services can coexist.
- Native HTTP server, request validation, streaming and cancellation.
- Ollama-compatible NDJSON streaming for generation/chat, including final completion chunks and error behavior.
- Correct model identity, tags, metadata, context parameters, templates and capability reporting.
- Map model names/tags to SIFO model manifests and SQLite-Git identities.
- Implement supported endpoints and return accurate errors for unsupported operations.
- Keep OpenAI-compatible routes available on the same SIFO engine without creating a second inference path.
- Expose SIFO health, runtime backend and diagnostics through SIFO-specific endpoints or logs, without breaking Ollama clients.

## Compatibility endpoint matrix

The current experimental surface and remaining work:

| Endpoint | Purpose | Requirement |
|---|---|---|
| `GET /api/version` | Server version | Compatible response |
| `GET /api/tags` | List available models | Implemented for the loaded SIFO model |
| `POST /api/show` | Model metadata/template | Implemented for the loaded SIFO model |
| `POST /api/chat` | Chat generation | Experimental SIFO graph; requires model chat template |
| `POST /api/generate` | Text generation | Experimental SIFO graph |
| `POST /api/embed` | Embeddings | Supported only when an embedding model/runtime exists |
| `POST /api/embeddings` | Legacy embedding clients | Implement or return documented compatibility error |
| `POST /api/pull` | Download model | Only support a safe SIFO registry/import mapping; never pretend an unavailable model was pulled |
| `POST /api/create` | Create model from a Modelfile | Support only the explicitly implemented compatible subset |
| `POST /api/copy`, `DELETE /api/delete` | Model management | Map safely to SIFO model aliases/manifests; protect source artifacts |

The exact request and response schemas must be pinned against documented Ollama API behavior and covered by contract tests. Do not assume that accepting JSON alone establishes compatibility.

## Native request path

```text
Ollama CLI / desktop client
          |
          | Ollama HTTP protocol
          v
SIFO compatibility HTTP server
          |
          v
Protocol adapter + schema validation
          |
          v
SQLite-Git active orchestrator
          |
          v
SIFO native inference runtime
       /       \
  CPU reference  Mandatory Vulkan backend (CPU inference only without compatible Vulkan GPU)
          |
          v
SQLite tensor chunks + bounded caches
          |
          v
Ollama-compatible streaming response
```

The protocol adapter must not invoke an Ollama process, llama-server, llama.cpp runner or external model server.

## Model naming and lifecycle

- A SIFO model imported from `.sifomodel` appears in `/api/tags` with an Ollama-compatible name/tag representation.
- `/api/show` returns truthful metadata derived from the pinned SIFO manifest.
- `ollama run <name>` must resolve to the SIFO model identity and use SIFO's tokenizer, template and generation configuration.
- A model is not listed as runnable until its tokenizer, required tensors and inference implementation are available.
- Pull/import is an explicit model acquisition workflow. It must verify source revision, license, checksums and SQLite import integrity.
- Unsupported Modelfile directives, quantization formats or lifecycle actions must return clear errors rather than silently being ignored.

## Isolation and coexistence

- Do not edit the user's Ollama systemd unit, config, models, environment or data directory.
- Do not stop or restart Ollama.
- SIFO uses its own service, configuration, model database, cache and logs.
- Installer chooses a separate configurable port and checks for conflicts.
- User opts into directing a CLI/application to SIFO by setting its endpoint. Reverting the endpoint returns the CLI to the normal Ollama daemon.
- SIFO uninstall removes only SIFO files and services.

## Verification gates

1. Contract tests for every supported endpoint, field, status code and error case.
2. Streaming tests that consume chunks incrementally and validate the terminal chunk.
3. Official Ollama CLI smoke test using `OLLAMA_HOST` pointed at SIFO.
4. `ollama list` shows the SIFO model with accurate metadata.
5. `ollama run <sifo-model>` completes a real prompt and returns generated text.
6. Process tree proves there is no Ollama or llama.cpp inference subprocess.
7. Trace proves the request passed through the SIFO Vulkan runtime and SQLite tensor reader whenever a compatible physical Vulkan GPU is available; the CPU hardware-compatibility path is allowed only when no such GPU exists.
8. Test coexistence with a separate stock Ollama daemon and confirm SIFO installation/uninstallation leaves it untouched.
9. Document supported CLI commands and a compatibility matrix; do not advertise full compatibility until all listed gates pass.

## Status

Implemented foundations:
- Streaming .sifomodel directory import/export with SQLite tensor shards, manifest inventory, checksum validation and staged model promotion.
- SIFO-owned Ollama-compatible HTTP bridge with GET /api/version, GET /api/tags, GET /api/ps, POST /api/show, POST /api/chat and POST /api/generate.
- CLI command: `sifo ollama-native-serve --port 11435 --backend auto`. It does not launch, modify, stop or proxy to the stock Ollama daemon.
- Experimental OLMo 3 Stage 4 reference graph with CPU operators and optional Vulkan dense-matmul acceleration. Chat requests use the model's sandbox-rendered Jinja template. Common temperature/top-k/top-p/seed/repetition/stop/context options are mapped; unsupported options fail explicitly.
- CI currently validates synthetic graph fixtures and protocol behavior, not the actual pinned OLMo 3 checkpoint on Vulkan hardware.

Known gaps (do not advertise full Ollama compatibility):
- Real-checkpoint logits and prompt-output parity against official Transformers remains unverified.
- Vulkan accelerates dense matrix products only; attention, RoPE, RMSNorm and KV management remain host-side.
- Streaming currently emits the completed response as one content chunk, not incremental token chunks; cancellation is not implemented.
- Embedding, pull, create, copy, delete and other Ollama endpoints are not implemented.
- Official Ollama CLI end-to-end smoke test and coexistence test remain outstanding.
