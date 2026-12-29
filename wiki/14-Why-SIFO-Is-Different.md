# Why SIFO Is Different

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## The central idea

**SIFO is not designed to be another chat interface that hands a prompt to someone else's model server. It is designed to become the platform that owns the model lifecycle.**

That means SIFO is responsible for how a supported model is imported, identified, validated, stored, orchestrated, executed and exposed to applications. SQLite is a core part of that architecture; Git provides versioned control and engineering history; the SIFO-native runtime performs inference.

The current implementation is an experimental first step built around OLMo 3 1B Stage 4 Instruct. The broader architecture is intended to grow beyond that one checkpoint.

## 1. SQLite is more than a place for chat history

In many applications, SQLite or another database is used only for settings, logs or conversation history. SIFO takes a different approach.

Its model store uses SQLite to hold:
- model tensor data and independently addressable chunks;
- tensor names, shapes, dtypes and metadata;
- tokenizer, configuration and chat-template assets;
- model identity, provenance and integrity information.

The native runtime reads the stored checkpoint through SIFO's SQLite storage layer. Large projection matrices can be read in bounded row tiles, while a byte-bounded cache keeps selected tensors available. This is designed to avoid eagerly materialising the entire model in memory.

**Why this matters:** model storage, metadata and integrity checks have one structured home that SIFO can inspect and manage. The database is part of the model platform, not merely an accessory to a separate runner.

SQLite does not perform neural-network mathematics by itself. SIFO's native runtime performs the computation; SQLite supplies the verified model data.

## 2. SIFO owns the native inference path

The current OLMo 3 path is:

~~~text
OLMo 3 checkpoint
       |
       v
SIFO importer and validation
       |
       v
SQLite model store
       |
       v
SIFO-native OLMo 3 runtime
       |
       +---- CPU reference / no-Vulkan hardware fallback
       |
       +---- Mandatory Vulkan compute graph on Vulkan-capable GPUs
       |
       v
SIFO local service and web chat
~~~

The runtime uses SIFO's own checkpoint reader and native OLMo 3 execution code. It does not need the stock Ollama daemon, `ollama serve`, llama.cpp or `llama-server` to execute this native model path.

This is a meaningful architectural distinction:

| Integration pattern | Where inference happens |
|---|---|
| A frontend that calls an external model server | In the separately installed server or runner. |
| SIFO's current native OLMo 3 path | In SIFO's own native runtime, reading the model from SQLite. |

SIFO can also expose an experimental Ollama-compatible HTTP protocol so existing clients can communicate with the SIFO service. That does not make the stock Ollama daemon the inference engine. The protocol is a compatibility surface; the executor behind it is SIFO-native.

The current Vulkan implementation accelerates dense matrix multiplication only. Attention, positional encoding, normalization, KV-cache work and other graph operations are not yet fully GPU-executed. SIFO therefore must not be described as a complete Vulkan inference engine today.

## 3. SQLite-Git orchestration makes workflows durable and reviewable

SIFO also applies SQLite to orchestration, not only model storage.

The current SQLite-Git orchestration engine persists:
- registered repository information;
- workflow runs and typed action plans;
- task sequence and task status;
- action results and errors;
- audit events and approval state.

Git remains the tool that performs the actual version-control operations. SQLite keeps the plan and execution history that explain what was requested and what happened.

The current action set includes repository inspection (status, diff, log and branches), read-only SQLite inspection, and selected repository changes such as creating a branch, staging paths and committing. Write actions are marked as approval-required. SQLite inspection uses read-only connections and query restrictions; it does not provide arbitrary write-capable SQL.

This creates a useful design principle: **an AI-generated suggestion is not automatically permission to change a repository.** Plans are validated, persisted and explicitly approved before the write actions run.

### Important current boundary

The orchestrator's deterministic no-model mode supports a small set of recognised repository intents. Its separate model-generated planning mode currently has an optional Ollama-compatible planner adapter when a model is explicitly selected. That adapter is distinct from the SIFO-native OLMo inference service and is not required for the native chat/model execution path.

Replacing that optional planner connection with a SIFO-native planning model is a future integration goal. SIFO should not claim that every AI-assisted orchestration mode is already independent of Ollama.

## 4. A future model-conversion pathway — not a one-model product

OLMo 3 is the first reference model, not the definition of SIFO's limits.

The Universal Model Factory design aims to make supported models follow a consistent lifecycle:

~~~text
Upstream model files
        |
        v
Inspect architecture, license and provenance
        |
        v
Select a compatible import adapter
        |
        v
Map weights, tokenizer and processor assets
        |
        v
Create a versioned SIFO model manifest
        |
        v
Store and verify model data in SQLite
        |
        v
Select a native architecture/task adapter
        |
        v
Validate mandatory Vulkan execution against the CPU correctness reference
        |
        v
Expose the model through SIFO APIs
~~~

The long-term ambition is to support many model families through this shared foundation:

- **Language models** for chat, reasoning and text generation.
- **Embedding and reranking models** for semantic search and retrieval.
- **Encoder-decoder models** for translation and other sequence-to-sequence tasks.
- **Vision models** for image understanding and visual recognition.
- **Speech and audio models** for transcription, audio understanding and speech generation.
- **Multimodal models** that combine text with image, audio or other inputs.
- **Other model graphs**, such as diffusion models, when their architecture and runtime requirements are implemented.

This does not mean every upstream model can already be converted or run. Model families have different tensor layouts, tokenizers, processors, attention rules, operators and runtime needs. Each adapter must be implemented and tested for the exact model architecture and configuration.

The vision is ambitious but concrete: **one SIFO-managed model lifecycle, expanded model by model — rather than a separate pile of unrelated runners and storage schemes.**

## 5. Why this architecture could be valuable

The potential benefits are architectural, not unverified benchmark claims:

- **Less dependence on a separate inference daemon:** the supported native model path is owned by SIFO.
- **Inspectable model data:** tensor metadata, model assets and integrity information live in a structured store.
- **Bounded data access:** the runtime can request tensor chunks and tiles instead of eagerly loading the whole model.
- **Durable orchestration:** plans, task progress and audit records survive beyond a single in-memory request.
- **Reviewable changes:** Git operations are scoped and write actions require explicit approval.
- **A path to model diversity:** import and architecture adapters can add new model families without changing the core storage principles.
- **One local platform:** model management, inference, APIs and user-facing workflows can evolve together.

These principles do not automatically make SIFO faster, smaller or more accurate than another runtime. Performance and memory use must be measured against comparable models, quantization, context lengths and hardware.

## 6. What is implemented versus what is the ambition

| Area | Current position |
|---|---|
| SQLite tensor store | Implemented for the selected model path, with metadata, chunks and integrity checks. |
| Native OLMo 3 inference | Mandatory Vulkan inference on compatible GPUs; CPU graph retained for reference and no-compatible-GPU hardware fallback. |
| Vulkan inference | Vulkan compute for supported graph operators; full device residency and transfer elimination remain engineering work. |
| SQLite-Git orchestration | Implemented typed repository actions, persistent run/task records and approval flow. |
| No-Ollama native inference | The current native OLMo 3 path does not require Ollama or llama.cpp. |
| Ollama-compatible client API | Experimental subset served by SIFO; not the stock Ollama daemon. |
| Model conversion | Current reference importer and SIFO package import/export exist; broad family coverage is future work. |
| Universal Model Factory | Architectural direction; each model family still needs a compatible adapter and tests. |
| Full federated Model Council | Future design, not a completed production subsystem. |

## A chat that can work with your files

SIFO's product vision goes beyond typed prompts. Users should be able to attach documents, spreadsheets, presentations, images, source code, audio and video directly to a conversation, then ask questions about those files.

The intended design keeps the same SIFO principles:
- a SQLite-governed attachment catalog with hashes, provenance and conversation references;
- local extraction and preprocessing for supported document and media formats;
- safe, bounded workers rather than arbitrary file execution;
- page, sheet, timestamp and source references in answers where the processor supports them;
- routing to a model that actually supports the requested input type;
- user-controlled retention and deletion.

This would make SIFO a workspace for working with information, not only a text chatbot. A PDF can be parsed as a document; an image can be processed with OCR or a vision model; audio can be transcribed; video can be represented through selected frames and its audio track. These are different processing tasks and must not be presented as if one text-only model automatically understands every raw format.

**Current status:** the chat now has multi-file upload, drag-and-drop, a local upload API, SQLite-chunked storage, document text extraction, media previews and attachment deletion. The OLMo 3 reference model remains text-focused: image understanding, OCR, audio transcription and video analysis are not yet available. The complete modality roadmap is documented in [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md).

## Keep exploring

- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md)
- [Model Storage and Packages](04-Model-Storage-and-Packages.md)
- [Inference and Architecture](05-Inference-and-Architecture.md)
- [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md)
- [Universal Model Factory engineering reference](../docs/UNIVERSAL-MODEL-FACTORY.md)
