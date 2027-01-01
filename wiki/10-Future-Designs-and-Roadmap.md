# Future Designs and Roadmap

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

SIFO's long-term vision is larger than a single chat model. The project aims to become a local-first AI platform with a unified model lifecycle, SQLite-backed storage and orchestration, and native execution adapters for many model architectures.

This page separates that vision from the current implementation.

## The foundation being built now

The active branch is centred on:
- SQLite-backed OLMo 3 model storage;
- a SIFO-native OLMo 3 CPU correctness/reference path and full-checkpoint acceptance workflow;
- limited Vulkan acceleration for dense matrix multiplication;
- SQLite-Git orchestration for typed, persisted repository actions;
- a SIFO-owned local service and browser chat;
- direct web/news/image/video/audio search;
- an experimental Ollama-compatible client interface;
- portable `.sifomodel` import/export.

The native OLMo 3 inference path does not require the stock Ollama daemon or llama.cpp. The separate orchestration module's current model-generated planning option still has an optional Ollama-compatible adapter; see [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md).

## The Universal Model Factory vision

The long-term goal is to make supported models follow one SIFO-managed lifecycle:

1. Inspect a source checkpoint and identify its model family, architecture, task and license.
2. Select a dedicated importer for that source format and architecture.
3. Validate tensor names, shapes, layouts, tokenizer/processor assets and provenance.
4. Convert the model into a versioned SIFO manifest and SQLite-managed tensor store.
5. Verify hashes, inventory and stored data before marking the model available.
6. Select a native architecture/task adapter for execution.
7. Use CPU as a correctness oracle and validate the mandatory Vulkan production path against trusted reference outputs.
8. Publish a truthful compatibility level and measured resource profile.

The goal is not to force every model into one identical neural-network graph. Storage, metadata, provenance and orchestration can share common contracts while each architecture keeps the operators and processor logic it actually needs.

## Model families that could be supported

Potential adapter families include:

- decoder-only language models for chat and text generation;
- encoder-only models for embeddings, classification and reranking;
- encoder-decoder models for translation and sequence-to-sequence work;
- vision encoders and vision-language models;
- speech recognition, audio understanding and speech-generation models;
- multimodal models that combine text, image, audio or video inputs;
- diffusion and other model graphs when their runtime requirements are implemented.

These are development directions, not a list of models currently supported. Each concrete model/configuration must pass its own import, storage, execution, parity and hardware tests. Safetensors, PyTorch state dictionaries, GGUF, ONNX and other source formats are candidates for dedicated import adapters; their appearance in design documents does not mean all are currently accepted by the active importer.

## Chat attachments and multimodal input

A first-class SIFO chat should let users attach files directly to their conversations. Target categories include PDFs and office documents, spreadsheets, presentations, images, source code, audio and video.

The intended feature includes multi-file selection, drag-and-drop, progress and cancellation, previews, file-type validation, local extraction, conversation-scoped context and user-controlled deletion.

The processing path should be modality-aware:
- document parsers extract text, page structure and tables;
- spreadsheet processors expose bounded sheet/table context;
- image processing uses local OCR and, when available, a compatible vision model;
- audio processing uses local speech recognition or a compatible audio model;
- video processing extracts selected keyframes and its audio track, with timestamp-aware results.

Original files and derived artifacts should be tracked by hashes and provenance in a SQLite-managed attachment subsystem. Large media should use bounded chunk storage and strict quotas; uploaded content must remain separate from model tensor records. Parsing should run in restricted workers and must never execute an attachment's code or macros.

The first attachment foundation is now implemented: multi-file upload, drag-and-drop, a local upload API, SQLite chunk storage, text extraction for supported documents, attachment references in chat, media previews and deletion. The remaining roadmap covers upload progress/cancellation, OCR and vision, audio transcription and understanding, video keyframes and timestamp-aware multimodal responses. The current OLMo 3 model is still text-focused. See [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md) for the exact status.

## Completing the native runtime

Vulkan is the required production inference backend whenever a compatible physical GPU exists; the CPU graph is a reference and no-compatible-GPU fallback only. The current Vulkan operator coverage and GPU residency still need completion. The longer-term runtime needs complete, correct and tested operator coverage, including attention, positional encoding, normalization, MLP operations, KV-cache management and the other operations required by each selected architecture.

Full Vulkan execution, operator parity, memory budgets, device selection and performance benchmarks remain engineering work.

## A fully SIFO-native orchestration planner

The SQLite-Git orchestration engine already persists plans, tasks, results and audit events and validates typed actions. Its deterministic mode supports a small set of requests without an AI model.

The current model-generated planning option uses a separately selected Ollama-compatible endpoint. The goal is to replace that optional planner connection with a SIFO-managed native model while retaining the same validators, allowlisted actions, explicit approvals and SQLite audit trail.

The key design rule remains: a model may propose a plan, but deterministic policy and explicit user approval control what can be executed.

## Model Council and federation

A future Model Council could select among installed SIFO-managed models by task, capabilities, language, modality, quality and measured resource budget.

The broader design also proposes federated SQLite databases and multiple Git repositories for orchestration, models, memory, skills, storage, telemetry and integration. The complete federated multi-database/multi-repository coordinator is not currently implemented.

## Skills and plugins

The skill/plugin design describes versioned capability packages with manifests, typed inputs/outputs, permissions, resource limits, provenance and sandboxing. This is an engineering contract and future direction, not a claim that a public plugin marketplace or fully sandboxed ecosystem is already available.

## What would count as real support?

A model should move through explicit compatibility levels:
- inspected;
- importable;
- storage verified;
- CPU executable;
- Vulkan executable;
- API ready;
- production qualified.

A model should not be advertised as runnable merely because its checkpoint can be downloaded or its tensors can be inserted into SQLite. The importer, native execution graph, output correctness, resource profile and failure behaviour all need evidence.

## Design references

- [Universal Model Factory](../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Federated Orchestration and Model Council](../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Skill and Plugin System](../docs/SKILL-PLUGIN-SYSTEM.md)
- [Tiered Storage and Memory](../docs/TIERED-STORAGE-AND-MEMORY.md)
- [Hybrid Vulkan–SQLite Runtime](../docs/VULKAN-SQLITE-RUNTIME.md)
- [SQLite-Git Orchestration](../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Engineering Roadmap](../ROADMAP.md)

A design document is a specification or proposal unless its implementation and acceptance tests demonstrate that the described behaviour exists.
