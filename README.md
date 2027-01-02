> **ABSOLUTE INFERENCE POLICY — VULKAN IS REQUIRED (NORMATIVE, ALL PHASES P0–P6)**  
> 1. Every SIFO model-inference command, installer, and native server MUST use the Vulkan backend by default. `SIFO_BACKEND` defaults to `vulkan`; `auto` and `cpu` inference modes are not supported.  
> 2. Prefer a compatible physical Vulkan compute GPU. If none exists, use Mesa Lavapipe/llvmpipe (software Vulkan). Both paths use the Vulkan compute API.  
> 3. If neither physical Vulkan nor Mesa software Vulkan can initialize, or any required Vulkan operation/allocation/dispatch fails, fail closed with an actionable error. Never continue installation or inference on CPU.  
> 4. CPU model arithmetic and inference are FORBIDDEN. CPU is permitted only for SQLite/file/model-weight I/O, bounded host-RAM staging, tokenization, scheduling/control flow, HTTP/API handling, and text decoding.  
> 5. Never silently switch to NumPy CPU inference, OpenGL, SwiftShader, or another non-Vulkan compute backend.  
> 6. This policy applies to development, tests, CI, packaging, installation, launchers, and production runtime for every phase P0–P6. A software-only CI runner does not qualify physical-GPU acceleration.  
> 7. **New Chat isolation is mandatory:** New Chat MUST always create a separate conversation, even while another response is streaming. The existing response remains bound to its original conversation; new messages are queued for their selected conversation. Conversation IDs, prompts, attachments, history, streaming output, status indicators, and Stop controls MUST never leak across conversations. This is a release-blocking invariant with a real-browser regression test.  
>
> This block is authoritative and overrides any older contradictory wording elsewhere in this document. Vulkan is mandatory; Mesa software Vulkan is the only compute fallback, not CPU inference.

# SIFO — A Native AI Platform Built Around SQLite

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan compute GPU. Only when no compatible physical Vulkan GPU exists, use Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan remains the compute API in both cases. Never switch model arithmetic to ordinary CPU, OpenGL, SwiftShader or another backend. If Mesa Vulkan is unavailable or a mandatory Vulkan operation fails, stop with a clear diagnostic. CPU may perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow and independent reference tests.

**Bahasa / Language:** [Bahasa Indonesia — README](README.id.md) · [Wiki Indonesia](wiki/id/Home.md) | [English README](README.md) · [English Wiki](wiki/Home.md)


<p align="center">
  <strong>One platform. One SQLite-first model store. SIFO's own inference runtime.</strong>
</p>

<p align="center">
  <em>Bring AI models into a system you can inspect, manage and run yourself — without making Ollama or llama.cpp the engine underneath.</em>
</p>

SIFO is an experimental, local-first AI platform built around a different idea: **the AI platform should own the model lifecycle, not just provide a chat window in front of someone else's runtime.**

SIFO brings together SQLite-backed model storage, durable SQLite-Git orchestration, a SIFO-native inference path, and a local web interface with direct web and media search. Its long-term direction is a common way to import, validate, manage and execute many kinds of AI models through one coherent platform.

> **Current status (branch `sifo-ai-native-004`):** experimental engineering preview centered on the OLMo 3 1B Stage 4 Instruct reference runtime. The DeviceTensor-chained Vulkan graph keeps hidden activations, Q/K/V, attention and residual/MLP intermediates, KV ring cache, final hidden states, logits and sampling device-resident across dependent operators. Model weights use a bounded Vulkan resident cache when safe, or bounded SQLite tile streaming otherwise. P4/P5/P6-SOFTWARE implementation and pinned-checkpoint Mesa Vulkan parity are recorded as verified in the shader specification. Physical-GPU qualification and Vulkan-max performance acceptance remain separate and NOT_RUN. Vulkan model inference is mandatory on every machine: use a compatible physical Vulkan GPU first, then Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists. If neither Vulkan adapter is usable, fail closed. CPU model inference is forbidden. SQLite/file I/O, bounded host-RAM staging, tokenization and control flow may remain on the host. See [Vulkan shader specification](docs/VULKAN-SHADER-SPEC.md) for implementation details and remaining acceptance gates.

<p align="center">
  <a href="wiki/Home.md"><strong>Explore the SIFO Wiki</strong></a> ·
  <a href="wiki/14-Why-SIFO-Is-Different.md"><strong>Why SIFO Is Different</strong></a> ·
  <a href="wiki/02-Getting-Started.md"><strong>Get Started</strong></a> ·
  <a href="https://github.com/realsifocopypaste333/sifo-ai-model/issues"><strong>Contribute / Report an Issue</strong></a>
</p>

---

## The idea behind SIFO

Many AI deployments rely on a separate inference server to load and execute a model. SIFO is exploring a more integrated alternative: **model data, model identity, orchestration and execution are managed as parts of one SIFO-owned system.**

Instead of treating SQLite as a place to keep chat history, SIFO uses it as a structured model-data foundation. Model tensors and supporting assets can be stored in SQLite, verified with integrity metadata, and read by the native runtime in bounded pieces. A separate SQLite-backed orchestration engine persists plans, task state and audit records. Git versions the code, schemas, manifests and policies that define how the system works.

The result is not simply a new interface for an existing model server. It is a different architecture for building and operating a local AI platform.

## What makes SIFO different

### 1. SQLite is part of the model architecture

SQLite is not just a conversation database in SIFO. It is the structured store for model tensors, tensor metadata, tokenizer/configuration assets and integrity information.

The native runtime can read selected tensor chunks and matrix tiles from SQLite instead of requiring the entire model to be eagerly loaded into memory. This gives SIFO a foundation for controlled storage, verification and out-of-core access.

### 2. Native inference — not an Ollama or llama.cpp wrapper

SIFO's production model-compute backend is always Vulkan: physical GPU first, Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists. Missing kernels, insufficient device memory or any Vulkan failure produce an explicit error, never ordinary CPU model inference. CPU remains available for SQLite I/O, bounded RAM staging, tokenization/control flow and independent reference tests.

**SIFO does not need the stock Ollama daemon, `ollama serve`, llama.cpp or `llama-server` to perform this native inference path.** An Ollama-compatible HTTP interface exists so compatible client applications can talk to SIFO; that protocol adapter is a doorway into SIFO, not the engine running the model.

### 3. SQLite-Git orchestration

SIFO uses SQLite for durable orchestration records — registered repositories, plans, task status, results and audit events — while Git performs scoped repository operations.

The orchestration layer validates typed actions rather than handing a model unrestricted shell access. Read-only inspection is separated from changes that require explicit approval. This is a foundation for transparent, recoverable and reviewable AI-assisted workflows.

### 4. A path toward many model families

OLMo 3 is the current reference implementation, not the intended limit of SIFO. The long-term Model Factory design aims to bring many kinds of pretrained models into a common SIFO-managed lifecycle: inspect the source, validate its provenance and license, import its tensors and assets, select an architecture adapter, verify the stored model, and execute it through SIFO's native runtime.

The ambition includes language, embedding, reranking, vision, speech, audio and multimodal model families. Each family needs its own validated importer, tokenizer or processor support, native operators and compatibility tests. **This is the future direction — broad universal model support is not yet implemented.**

### 5. One coherent platform, with inspectable boundaries

| Component | SIFO's responsibility |
|---|---|
| **SQLite model store** | Model tensors, metadata, assets and integrity records. |
| **SQLite orchestration** | Durable plans, task state, results and audit history. |
| **Git** | Versioned source code, schemas, manifests, policies and workflows. |
| **Native runtime** | Executes supported models without delegating inference to Ollama or llama.cpp. |
| **SIFO service and UI** | Local chat, API access and separate direct-search results. |

This separation is intentional: model weights do not belong in Git, and the native runtime is not confused with a client-compatibility protocol.

## What you can try today

- **Local AI chat** through SIFO's browser interface.
- **Configurable generation controls** for temperature, top-p and response length, with up to 1,024 new tokens per response.
- **SQLite-backed OLMo 3 inference** through SIFO's native runtime.
- **Vulkan-required model inference**: the current OLMo 3 reference path uses a DeviceTensor-chained Vulkan graph with device-resident activations, KV cache, logits and sampling. SQLite weights use bounded resident caching or tiled streaming. Software-Vulkan qualification is distinct from physical-GPU qualification; CPU model inference is forbidden.
- **Direct web, news and Wikipedia search** from the chat interface.
- **Image, video, music and audio discovery** with separate result views and pagination.
- **A SIFO-owned HTTP service** with an experimental Ollama-compatible subset for client applications.
- **Portable `.sifomodel` import/export** for SIFO-managed model packages.

SIFO's local inference path is designed to run on your machine. Web and media search, source previews, installation downloads and model acquisition require internet access.

**New Chat isolation invariant:** creating a new conversation must never be blocked by an active response. The old response continues in its original chat, while messages sent to the new chat enter a separate queue and retain their own conversation history and attachments. The streaming indicator and Stop action stay scoped to the conversation that owns the active request.

## File uploads and multimodal chat

SIFO chat is intended to become a workspace for **your files as well as your questions**. The product requirement includes attaching documents, PDFs, spreadsheets, presentations, images, source code, audio and video directly to a conversation.

**File attachments are now available in the chat.** Use the Attach files button or drag files into the composer. You can add multiple files, see their status, preview supported media, download attachments and delete them from a conversation.

The current implementation accepts common PDFs, DOCX/ODT/RTF documents, TXT/Markdown, CSV/TSV, XLSX, PPTX, source code, images, audio and video. Originals are streamed directly into a separate local SQLite attachment database in bounded chunks, with file hashes and conversation-scoped references. SIFO does not impose a fixed per-file, per-batch or per-conversation byte quota; practical capacity depends on available storage. The current interface accepts up to 8 files per upload request and 12 files per conversation. Supported text and office documents are extracted locally and their text can be included in the SIFO chat context.

**Important modality boundary:** the OLMo 3 reference model is text-focused. Images, audio and video can currently be uploaded and previewed, but raw visual/audio/video understanding, OCR, transcription and timestamp-aware video analysis are not yet implemented. Scanned PDFs also need OCR before their page images can be understood. Upload progress indicators and cancellation during an active upload remain future UI improvements. Large originals are stored in full; automatic text extraction has a separate 64 MiB parser-input safety window, and compressed-document expansion is separately bounded. A file larger than the parser window remains downloadable but is not automatically extracted into chat context. See the [Chat Attachments and Multimodal Input specification](wiki/16-Chat-Attachments-and-Multimodal-Input.md) for supported formats, limits and the next stages.

## Try SIFO on Linux

The current installer targets 64-bit Debian-based Linux systems and requires Python 3.11 or newer. It checks required disk space before installing dependencies or downloading the model database.

~~~bash
git clone --branch sifo-ai-native-004 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
./install.sh
~~~

The installer defaults to `SIFO_BACKEND=vulkan`, probes a Vulkan compute adapter, and stops if physical or Mesa software Vulkan cannot initialize. CPU model inference is never enabled. After successful model verification, the installer starts SIFO and asks your desktop's default browser to open:

**http://127.0.0.1:11435/**

Everyday controls:

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

The installer starts SIFO once after installation. It does not configure automatic startup at login or boot. On a headless machine, it prints the URL instead of opening a browser.

Start with the [Getting Started guide](wiki/02-Getting-Started.md), then read the [Installation and Operations guide](wiki/03-Installation-and-Operations.md).

## Current capabilities and honest boundaries

SIFO's current native reference target is **OLMo 3 1B Stage 4 Instruct**. The CPU graph is retained as a correctness/reference oracle, not as an inference fallback. The runtime prefers a compatible physical Vulkan GPU; only when none is available does it use Mesa Vulkan software (Lavapipe/llvmpipe). If neither is available, or a required Vulkan operation fails, inference stops with a clear diagnostic. CPU remains responsible for SQLite/file I/O, bounded host-RAM staging, embedding-row retrieval, tokenization and request/control flow. OLMo 3 activations, attention/MLP intermediates, KV cache, logits and sampling are chained on Vulkan; model weights are cached when admitted by the safe memory budget and otherwise streamed from SQLite in bounded tiles. P5 and P6-SOFTWARE are verified; physical-GPU qualification remains separate and NOT_RUN. See [the end-to-end Vulkan-resident execution gate](docs/VULKAN-SHADER-SPEC.md#end-to-end-olmo-3-gpu-resident-execution-gate).

The SQLite-Git orchestration engine persists and validates workflow actions. Its deterministic planning path does not need an external model; a separate optional model-planning adapter can connect to an Ollama-compatible endpoint when explicitly selected. That optional integration is distinct from, and is not required by, SIFO-native OLMo inference.

The current Ollama-compatible interface is an experimental protocol subset. It does not mean that the stock Ollama daemon runs SIFO models, or that every Ollama API endpoint is supported.

See [Why SIFO Is Different](wiki/14-Why-SIFO-Is-Different.md) and [Current Project Overview](wiki/01-Project-Overview.md) for the full capability breakdown.

## The future: a common home for many AI models

SIFO's long-term goal is to make model conversion and execution more systematic. Rather than building a completely separate storage and orchestration stack for every model, SIFO aims to provide:

1. **A common model manifest** for identity, architecture, provenance, license, tensor inventory and runtime requirements.
2. **Import adapters** that convert supported upstream checkpoint formats into SIFO-managed storage.
3. **Architecture adapters** that implement the correct tokenizer/processor, model graph and operators for each model family.
4. **A shared SQLite-Git foundation** for integrity, versioning, orchestration and lifecycle management.
5. **Native execution backends** that are validated against trusted reference outputs and measured on real hardware.

This could eventually cover far more than text chat: embeddings, reranking, vision, speech, audio and multimodal workloads are all potential adapter families. The chat is also intended to accept user documents and media as first-class attachments, processed locally and routed only to compatible models. SIFO will only call a model supported when its importer, execution path and tests prove that it works.

Read the [Future Designs and Roadmap](wiki/10-Future-Designs-and-Roadmap.md) and the [Universal Model Factory reference](docs/UNIVERSAL-MODEL-FACTORY.md).

## Documentation

- [Branch Selection, Clean Synchronization, and Local Installation](wiki/19-Branching-and-Clean-Synchronization.md) — branch selection, verification of an existing local checkout, safe synchronization, and installation.
- [Settings and Configuration](wiki/20-Settings-and-Configuration.md) — detailed browser preferences, generation controls, knowledge memory, privacy, and Linux service settings.

The [SIFO Wiki](wiki/Home.md) contains beginner guides and detailed engineering references:

- [Why SIFO Is Different](wiki/14-Why-SIFO-Is-Different.md)
- [SQLite-Git Orchestration](wiki/15-SQLite-Git-Orchestration.md)
- [Chat Attachments and Multimodal Input](wiki/16-Chat-Attachments-and-Multimodal-Input.md)
- [Building SIFO from Scratch](wiki/17-Building-SIFO-from-Scratch.md)
- [Project Overview](wiki/01-Project-Overview.md)
- [Getting Started](wiki/02-Getting-Started.md)
- [Installation and Operations](wiki/03-Installation-and-Operations.md)
- [Model Storage and Packages](wiki/04-Model-Storage-and-Packages.md)
- [Inference and Architecture](wiki/05-Inference-and-Architecture.md)
- [Web and Media Search](wiki/06-Web-and-Media-Search.md)
- [HTTP API and Client Compatibility](wiki/07-HTTP-API-and-Client-Compatibility.md)
- [Security and Privacy](wiki/08-Security-and-Privacy.md)
- [Developer Guide](wiki/09-Developer-Guide.md)
- [Future Designs and Roadmap](wiki/10-Future-Designs-and-Roadmap.md)
- [Troubleshooting](wiki/11-Troubleshooting.md)
- [Glossary](wiki/12-Glossary.md)
- [Engineering Reference Index](wiki/13-Engineering-Reference-Index.md)

## Continuous Learning & Knowledge Memory

Native Chat supports an opt-in SQLite knowledge memory shared across conversations. Users explicitly save a conversation, can separately approve extracted attachment text, review saved records, search them later, and choose whether reviewed-only retrieval should inform future native answers. This retrieval memory does not retrain model weights automatically. See the [technical guide](docs/CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) and [Wiki chapter](wiki/18-Continuous-Learning-and-Knowledge-Memory.md).

## Contributing

SIFO is an evolving open-source engineering project. Reproducible bug reports, tests, documentation improvements and carefully reviewed code contributions are welcome. Include your operating system, Python version, exact command and relevant error output. Never include passwords, access tokens, private keys or personal data.

See the repository [Security Policy](SECURITY.md) for responsible vulnerability reporting.

## License

The project metadata declares **AGPL-3.0-or-later**, and the repository includes the complete root [LICENSE](LICENSE) text. A consolidated, release-specific third-party notices bundle is still outstanding; generate and review it against the exact resolved Flatpak dependencies before publishing a binary. The OLMo 3 Stage 4 checkpoint remains license-unverified, and the Molmo3-4B manifest leaves dataset/use-term review open. See the detailed [License Register](wiki/21-Licenses-and-Third-Party-Notices.md) and [technical compliance reference](docs/LICENSES-AND-THIRD-PARTY-NOTICES.md).

SIFO's software license does not re-license model checkpoints, training datasets, Python dependencies, operating-system packages, fonts, web/media content, or user uploads. The current OLMo 3 Stage 4 checkpoint manifest marks its license unverified, while the Molmo3-4B manifest records Apache-2.0 but leaves dataset/use-term review open. Check each artifact's own terms before redistribution or commercial use.
