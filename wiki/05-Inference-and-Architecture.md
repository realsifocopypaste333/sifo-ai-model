# Inference and Architecture

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## The defining distinction: SIFO runs its own native inference path

SIFO is not simply a frontend for the stock Ollama daemon or a launcher for llama.cpp. The current OLMo 3 reference model is stored in SQLite and executed through SIFO's own native checkpoint reader and model graph.

The native path does not require:
- the stock Ollama daemon;
- `ollama serve`;
- llama.cpp or `llama-server`;
- a remote AI inference API.

That statement applies to the current SIFO-native OLMo 3 inference path. It does not mean every separate SIFO component or optional integration is already independent of every external tool.

## High-level design

~~~text
OLMo 3 checkpoint
       |
       v
SIFO import + integrity checks
       |
       v
SQLite model store
       |
       v
SIFO-native OLMo 3 runtime
       |
       +---- CPU reference graph
       |
       +---- Vulkan dense matrix multiplication
       |
       v
SIFO local HTTP service
       |
       v
Browser chat / compatible clients
~~~

This is the current reference path, not a promise that every proposed subsystem is complete.

## The SQLite-Git split

| Layer | Responsibility |
|---|---|
| SQLite model store | Tensor chunks, tensor metadata, tokenizer/config assets and integrity records. |
| SQLite orchestration | Plans, task states, results, errors and audit events. |
| Git | Source code, schemas, manifests, policies, tests and engineering history. |
| Filesystem | SQLite database files, temporary artifacts, logs and user workspaces. |
| SIFO service | Local HTTP endpoints and request routing to the native model executor. |
| Browser | Chat interface and browser-local conversation/preferences data. |

SQLite provides structured data and persistence. Git provides version control. The native runtime executes the model.

## Selected model and native runtime

The current native target is **OLMo 3 1B Stage 4 Instruct** from `ArchSpace-Collection/OLMo3-1B-stage4-instruct`.

The project imports BF16 Safetensors weights and related assets into SQLite. The selected architecture is OLMo 3's causal language model architecture; it must not be confused with the repository's legacy OLMo-1 engine.

The runtime must preserve the model's exact configuration, including its attention schedule, sliding-window behaviour, positional encoding, tokenizer, chat template and cache semantics.

The native runtime reads model data through the SQLite checkpoint interface. Large projection matrices can be processed as bounded row tiles; a byte-bounded tensor cache avoids eagerly loading the complete checkpoint.

The repository's full-checkpoint workflow validates checkpoint import and integrity. CPU generation is a reference/hardware-fallback path only; Vulkan-capable machines must run production model inference through Vulkan. This is a meaningful implementation milestone, not a production-quality or performance guarantee for every system.

## CPU and Vulkan boundaries

Vulkan is the required production model-inference backend whenever a compatible physical Vulkan GPU is present. The CPU graph is retained for correctness/reference tests and for hardware fallback only when no compatible Vulkan GPU exists. Missing Vulkan operators are blocking errors, not CPU fallback opportunities. Some OLMo 3 graph operators and GPU residency work remain incomplete; those gaps must be closed in Vulkan before a Vulkan-capable system can qualify for production inference. They must not be silently executed on CPU. fully GPU-executed.

Therefore:
- SIFO is not yet a full-GPU OLMo 3 runtime.
- Vulkan support depends on the operating-system loader and GPU driver.
- A Vulkan-capable device does not imply that every model operation runs on the GPU.
- The project has not published a verified universal minimum RAM/VRAM requirement.
- A 2 GB RAM + 2 GB VRAM device is an engineering target to measure, not a guarantee.

## Ollama-compatible protocol is not Ollama inference

SIFO exposes an experimental subset of the Ollama HTTP protocol for compatible client applications. This is a protocol adapter: a client can speak an Ollama-style API to the SIFO service, while SIFO resolves the request to its own native executor.

It does not mean:
- the stock Ollama daemon loads SIFO's SQLite tensors;
- SIFO requires Ollama to execute its native model;
- every Ollama endpoint or feature is supported.

The compatibility interface is optional for clients. The SIFO browser chat can communicate directly with SIFO's local service.

## Orchestration is a separate subsystem

The SQLite-Git orchestration engine persists typed plans, task states, results and audit events. Its deterministic planning mode supports a small set of repository intents without an AI model. A separate optional model-generated planning mode currently uses an Ollama-compatible planner endpoint when explicitly selected.

That optional planner integration is distinct from the SIFO-native OLMo inference service. A fully SIFO-native orchestration planner is a future integration goal. See [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md).

## Model-family expansion

The current OLMo 3 adapter is a reference path. Future support for other language, embedding, vision, speech, audio or multimodal models requires model-specific importers, tokenizers/processors, architecture graphs, native operators and compatibility tests.

The aim is a common model lifecycle with architecture-specific execution—not a promise that one generic transformer implementation can run every model.

## Request and prompt handling

Normal conversation is routed to the model. Explicit web and media search commands are routed to their dedicated providers and returned as separate results. SIFO's direct-search implementation avoids silently inserting search result content into the model prompt.

The browser interface currently stores conversations and display preferences in browser-local storage. This is separate from the SQLite model database and is not cross-browser or server-side AI memory.

## Architecture references

- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md)
- [Model Storage and Packages](04-Model-Storage-and-Packages.md)
- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md)
- [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md)
- [Universal Model Factory engineering reference](../docs/UNIVERSAL-MODEL-FACTORY.md)
- [SQLite-Git orchestration engineering reference](../docs/SQLITE-GIT-ORCHESTRATION.md)
