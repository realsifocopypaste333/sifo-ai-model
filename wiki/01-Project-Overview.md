# Project Overview

## What is SIFO?

**SIFO is an experimental local-first AI platform designed to own the model lifecycle.** Instead of only presenting a chat interface in front of a separate inference server, SIFO is building its own model storage, orchestration and native execution path.

The current native reference model is **OLMo 3 1B Stage 4 Instruct**. SIFO imports the checkpoint into SQLite and executes it through a SIFO-owned runtime. The platform also includes a SQLite-Git orchestration engine, a local web chat, direct web/media search and an experimental client-compatible HTTP interface.

SIFO is not a cloud AI service, a renamed Ollama distribution or a claim that every available model already runs.

## The SIFO architecture in one view

~~~text
Model checkpoint
      |
      v
SIFO importer + validation
      |
      v
SQLite model store
      |
      v
SIFO-native model runtime
      |
      v
SIFO local API + browser chat

SQLite orchestration <----> Git repositories
       |
       +---- plans, tasks, results, audit events
~~~

SQLite supplies structured model data and durable orchestration state. The native runtime performs neural-network computation. Git versions the source code, schemas, manifests, policies and engineering history.

## The advantages SIFO is pursuing

1. **A model store, not only a chat database.** SQLite holds model tensors, metadata, tokenizer/configuration assets and integrity information.
2. **Native execution.** The current OLMo 3 runtime reads its model from SQLite and runs through SIFO's own CPU graph. It does not depend on the stock Ollama daemon or llama.cpp for native inference.
3. **Durable orchestration.** SQLite persists plans, task states, results and audit events while Git performs scoped repository actions.
4. **Controlled operations.** Typed actions are validated; database inspection is read-only; repository writes require explicit approval.
5. **A path beyond one model.** The Universal Model Factory design aims to add more model families through dedicated import and architecture adapters, rather than treating all model architectures as interchangeable.

See [Why SIFO Is Different](14-Why-SIFO-Is-Different.md) for a detailed explanation.

## What users can try in this branch

| Capability | Current description |
|---|---|
| Local AI chat | Browser interface served by SIFO's local HTTP process. |
| Generation controls | Browser settings for temperature, top-p and maximum new tokens (1–1,024). |
| SQLite model store | Model tensors, assets, metadata and integrity records are stored in SQLite for the selected reference model. |
| Native CPU generation | SIFO-owned OLMo 3 CPU generation path with a repository acceptance workflow. |
| Vulkan compute | Dense matrix multiplication acceleration; the complete OLMo 3 graph is not yet GPU-executed. |
| SQLite-Git orchestration | Persistent run/task/audit records and validated Git/SQLite actions. |
| Direct web and news search | Search is handled by external providers separately from the model prompt. |
| Wikipedia lookup | English and Indonesian MediaWiki search API alongside web search. |
| Image search | Validated, deduplicated image collection with a verified archive. |
| Video search | YouTube-oriented result cards with official embeds and pagination. |
| Music and audio search | Discovery across supported public media providers, subject to provider availability and embedding rules. |
| API compatibility | Experimental SIFO-owned subset of the Ollama HTTP protocol for compatible clients. |
| Portable model package | Import/export support for the SIFO `.sifomodel` package format. |
| Chat file uploads | Multi-file upload, SQLite chunk storage, document extraction, media preview, download and deletion are implemented. Raw image/audio/video understanding remains future work. |

External search requires internet access. Provider availability, rate limits, redirects and embedding permissions can affect results.

## What SIFO does not promise yet

- Full GPU inference across every OLMo 3 operator.
- A verified minimum RAM/VRAM requirement or universal performance guarantee.
- Production-grade multi-user hosting or public-internet deployment.
- Full Ollama API compatibility.
- Support for every model architecture or every model file available online.
- A fully SIFO-native AI planner for every orchestration task. The current model-generated orchestration mode has a separate optional Ollama-compatible planner adapter.
- A complete federated multi-database, multi-repository Model Council or universal model-conversion service.
- OCR and image understanding, audio transcription, video keyframe analysis and full multimodal model support.

Some of these items appear in design documents and the roadmap. They are not current working features merely because their architecture is described. The first attachment implementation is already available: users can upload supported documents and media, store originals in SQLite chunks, extract text from supported document formats, preview media, download attachments and delete them. Raw image understanding and OCR, audio transcription, and video analysis remain future work.

## Project maturity

Treat SIFO as an engineering preview. Test on a machine you control, keep backups of important data and do not expose the local server to untrusted networks.

For details, read [Inference and Architecture](05-Inference-and-Architecture.md), [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md), [Security and Privacy](08-Security-and-Privacy.md) and [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md).
