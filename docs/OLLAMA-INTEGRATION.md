# Ollama and OpenAI-compatible integration

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

This document defines safe integration boundaries for the SQLite–Vulkan
runtime. It does not claim that the runtime or an Ollama adapter is implemented.

## 1. Important distinction

Ollama's Modelfile is a model packaging/configuration format. Its
`ADAPTER` instruction means a supported LoRA adapter (for example a
Safetensors or GGUF adapter), **not an arbitrary executable, Python script,
custom inference backend, or plugin hook**. Therefore this proposed file is
not valid as a custom-runner integration:

```text
FROM scratch
ADAPTER /absolute/path/to/olmo_sqlite_runner.py
```

A Modelfile's `FROM`, `TEMPLATE`, `SYSTEM`, and `PARAMETER` instructions
configure a model Ollama already knows how to load. They do not register a new
backend. A wrapper that reads JSON lines from stdin is also not automatically
compatible with Ollama's internal runner protocol.

Do not patch, replace, or interfere with the user's installed Ollama binary,
systemd service, Vulkan libraries, or model store as part of this project.

## 2. Supported integration target: standalone inference HTTP service

The recommended integration is a separate SIFO inference service whose production model-inference backend is Vulkan whenever a compatible physical Vulkan GPU is present; CPU inference is only the no-compatible-GPU fallback. The repository now has a concrete llama.cpp runner path: `model-serve-gguf` verifies the SQLite tensors, mounts a reconstructed GGUF file through read-only FUSE, and launches a separately supplied `llama-server` binary. Build that binary with Vulkan enabled if Vulkan inference is required. This is an OpenAI-compatible SIFO endpoint, not a model registered in stock Ollama.

- SQLite remains the canonical tensor store: metadata and each GGML tensor are stored separately as checksummed chunks.
- The FUSE view synthesizes GGUF headers/descriptors and maps reads to SQLite tensor ranges; no monolithic GGUF file is retained.
- The llama.cpp runner owns model loading, GPU offload, memory budgets, synchronization, KV cache and sampling.
- The HTTP server translates public request/response formats to runtime calls.
- It listens on a separate configurable address/port (default proposal:
  `127.0.0.1:11435`) and does not bind Ollama's default `11434`.
- It supports an OpenAI-compatible subset, initially
  `POST /v1/models` and `POST /v1/chat/completions`, with streaming SSE
  and non-streaming JSON.
- An optional Ollama-native HTTP compatibility layer may later implement
  `/api/chat`, `/api/generate`, `/api/tags`, `/api/show`, and version/
  lifecycle endpoints. This is API compatibility only; it is not a custom
  backend loaded by Ollama.

Open WebUI or another client that supports a custom OpenAI-compatible base URL
can connect directly to the SIFO service. This does not make the model appear
inside `ollama list` or cause the stock `ollama run` command to execute SIFO.

### Proposed OpenAI-compatible request

```http
POST /v1/chat/completions
Content-Type: application/json
```

```json
{
  "model": "olmo-1b-sqlite",
  "messages": [
    {"role": "system", "content": "You are helpful."},
    {"role": "user", "content": "Hello"}
  ],
  "temperature": 0.7,
  "max_tokens": 128,
  "stream": false
}
```

The service must validate model ID and sampling values, preserve role order,
apply the pinned OLMo chat/prompt formatting policy, enforce token/context
limits, and return actual generated tokens. It must never return a placeholder
string such as "Response generated." Errors must use stable JSON error objects
without leaking filesystem paths, secrets, or stack traces.

For streaming, emit correctly framed Server-Sent Events with incremental
content deltas and a final `[DONE]` event. Disconnect/cancellation must stop
generation and release request-owned resources safely.

## 3. OpenAI client example

Once the SIFO HTTP service is actually implemented and running:

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:11435/v1",
    api_key="local-sifo",
)

result = client.chat.completions.create(
    model="olmo-1b-sqlite",
    messages=[{"role": "user", "content": "Hello"}],
    stream=False,
)
print(result.choices[0].message.content)
```

This is a client contract/example, not a claim that port 11435 is currently
served. The server must be implemented and tested before this example works.

## 4. Can this be called using `ollama run`?

Not by adding `ADAPTER` to a Modelfile and not by launching a Python script
through a guessed stdin JSON protocol.

There are two distinct future paths:

1. **API client path (recommended):** clients call SIFO's HTTP endpoint
   directly. Ollama remains installed and independent. This is the smallest,
   safest, and easiest-to-maintain integration.
2. **Native Ollama fork (optional, high maintenance):** maintain a separate
   fork and implement a real backend integration at the server/runner/model
   loading and scheduling boundaries used by the exact pinned Ollama revision.
   This requires understanding its internal protocol, model lifecycle,
   streaming, cancellation, concurrency, memory accounting, and error handling.
   It is not a Modelfile-only change. Do not patch the user's installed
   deployment; build and test an isolated fork first.

The repository includes an optional public-API compatibility shim used with `model-serve-gguf --ollama-compat`. It exposes a SIFO model through `OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo-olmo3` by translating Ollama `/api/chat` and `/api/generate` requests to a separately running llama.cpp server. This lets the Ollama CLI speak to the SIFO endpoint, but it is **not** the Ollama daemon, does not register the model in the default Ollama store, and does not implement Ollama's internal runner protocol. The model bytes remain in SQLite; llama.cpp reads the reconstructed virtual GGUF over FUSE.

An HTTP service that mimics some Ollama API endpoints may be useful to clients,
but it is not equivalent to making the stock Ollama CLI load an arbitrary
SQLite backend. Compatibility must be tested endpoint-by-endpoint and against
a pinned CLI version.

## 5. Required HTTP service architecture

Planned modules (not yet implemented):

- `sifo.server.app`: application factory and lifecycle.
- `sifo.server.schemas`: validated request/response schemas.
- `sifo.server.openai`: OpenAI-compatible model listing and chat completions.
- `sifo.server.ollama_api`: optional Ollama HTTP API compatibility routes.
- `sifo.server.streaming`: SSE framing, cancellation and backpressure.
- `sifo.runtime.service`: shared runtime/model lifecycle and request admission.

The server must:
- initialize the model once and share it safely across requests;
- serialize GPU work according to device capability; never move model arithmetic to CPU when a compatible Vulkan GPU is present;
- apply bounded concurrent-request and memory admission limits;
- keep per-request conversation state separate;
- handle disconnect, timeout, shutdown and Vulkan device loss;
- expose health/readiness and model metadata without exposing secrets;
- bind to loopback by default, with explicit opt-in for LAN access;
- never change Ollama's service, ports, environment, Vulkan configuration,
  or model directory.

## 6. Implementation and acceptance order

1. Parse GGUF metadata and tensor descriptors, store every tensor separately in SQLite, and expose a seekable read-only virtual GGUF file. A FUSE prototype and `llama-server` launcher now exist; validate against real OLMo 3 Q4_K_M files and measure mmap/page-cache behavior.
2. Finish and validate the native SIFO Vulkan compute backend against CPU operator outputs; the llama.cpp runner is a separate interim inference path.
3. Implement a managed runtime service interface with cancellation and memory admission.
4. Implement non-streaming `/v1/chat/completions` and `/v1/models`.
5. Add SSE streaming, usage accounting, timeouts and disconnect cancellation.
6. Add optional Ollama HTTP API-compatible routes only where useful.
7. Test with OpenAI SDK and Open WebUI using the separate SIFO endpoint.
8. Consider a native Ollama fork only if the user explicitly wants stock
   `ollama run` to dispatch to SIFO.

No step may be marked complete merely because a sample wrapper or route exists.
The endpoint must produce correct generated text from the SQLite model and pass
memory, cancellation, concurrency, and compatibility tests.

## 7. Official references

- [Ollama Modelfile reference](https://docs.ollama.com/modelfile): Modelfile
  instructions configure a supported model; `ADAPTER` is an adapter directive.
- [Ollama API introduction](https://docs.ollama.com/api): local API base URL and
  API usage.
- [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility):
  supported OpenAI-compatible client endpoints and request fields.



## 8. Review of the proposed `ollama_adapter.py` and Modelfile

The proposed adapter is not an Ollama integration merely because it reads
newline-delimited JSON from stdin and prints a JSON object. That is a
user-defined subprocess protocol. It is not a documented generic extension
point that stock Ollama discovers from a Modelfile.

Specific problems in the example:

- There is no documented Modelfile instruction that registers an arbitrary
  Python executable as a model runner. `ADAPTER` refers to a supported
  model adapter, not an executable. Adding `ollama_adapter.py` to the
  repository does not cause Ollama to launch it.
- Do not assume a request schema containing only `prompt`, or a response
  containing only `response` and `done`, matches any internal runner
  contract. The public Ollama HTTP API and its internal runner protocol are
  different interfaces.
- The shown `ENV MODEL_DB=...` line is not a documented Modelfile directive.
  Runtime configuration belongs in the SIFO service environment/configuration,
  not in an invented Modelfile instruction.
- The sample catches every exception and returns its raw text. A production
  service must return structured, sanitized errors and log diagnostics
  separately; it must not expose paths, secrets, or stack traces to clients.
- The sample creates storage and Vulkan objects without explicit lifecycle,
  cleanup, cancellation, device-loss handling, admission control, or
  concurrency policy. A long-running server must own one managed runtime
  lifecycle rather than initialize an engine for every request.
- It assumes `engine.generate(prompt)` already exists and works. Until real
  SQLite-backed autoregressive inference passes the acceptance tests, this
  wrapper would only conceal a missing runtime.

### Supported implementation choices

1. Implement SIFO's own HTTP service first, on its separate loopback port,
   using the OpenAI-compatible contract in this document. This is the
   supported initial integration and can be connected to clients that accept
   a custom OpenAI base URL.
2. Optionally implement selected Ollama *public HTTP API* routes on the SIFO
   service for compatible clients. This is API emulation, not a model
   registered in the user's Ollama daemon; compatibility must be tested
   against a pinned Ollama client version.
3. Only if native `ollama run` integration remains a hard requirement, create
   a separate, version-pinned Ollama fork/backend project. First document and
   test the exact upstream extension boundary and process contract, then
   implement lifecycle, streaming, cancellation, concurrency, and resource
   management there. Never patch the user's installed Ollama deployment.

Do not add a misleading root-level `Modelfile` or label a stdin JSON-lines
script as an Ollama adapter until an actual supported host contract exists.
