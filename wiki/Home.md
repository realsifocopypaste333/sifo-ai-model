# SIFO Wiki

**Language:** [English](Home.md) · [Bahasa Indonesia](id/Home.md) · [README Indonesia](../README.id.md)


Welcome to the documentation for **SIFO — a native AI platform built around SQLite**.

SIFO's central idea is to own the model lifecycle: import and verify supported models, store model data in SQLite, persist orchestration in SQLite, version the platform through Git, and execute supported models through SIFO's own runtime.

The current implementation is an experimental OLMo 3 reference path. The long-term vision is a common foundation for many model families, each added through a validated importer and architecture adapter.

## Start here

- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md) — the architecture, advantages and long-term model-conversion vision.
- [Project Overview](01-Project-Overview.md) — implemented features, limits and experimental status.
- [Getting Started](02-Getting-Started.md) — first local installation and chat.
- [Settings and Configuration](20-Settings-and-Configuration.md) — appearance, generation, memory, privacy, and Linux launcher settings.
- [Licenses and Third-Party Notices](21-Licenses-and-Third-Party-Notices.md) — AGPL, Python dependencies, model licenses, system packages, and outstanding compliance gaps.
- [Building SIFO from Scratch](17-Building-SIFO-from-Scratch.md) — a detailed, code-oriented walkthrough from a clean checkout through SQLite storage, model import, native inference, orchestration, chat, tests, and packaging.
- [Continuous Learning and Knowledge Memory](18-Continuous-Learning-and-Knowledge-Memory.md) — opt-in, reviewed SQLite knowledge available across Native Chat conversations.
- [Installation and Operations](03-Installation-and-Operations.md) — prerequisites, disk checks, lifecycle commands and uninstall.
- [Branching and Clean Synchronization](19-Branching-and-Clean-Synchronization.md) — the active integration branch `sifo-ai-native-004`, local MATCH verification, safe updates, and installation from an existing checkout.

## How SIFO works

- [Model Storage and Packages](04-Model-Storage-and-Packages.md) — SQLite tensor storage, model integrity and .sifomodel packages.
- [Inference and Architecture](05-Inference-and-Architecture.md) — the SIFO-native execution path, CPU/Vulkan boundaries and service routing.
- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md) — durable plans, task records, audit events and controlled Git actions.
- [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md) — current file uploads and document extraction, plus the roadmap for vision, audio and video understanding.
- [Continuous Learning and Knowledge Memory](18-Continuous-Learning-and-Knowledge-Memory.md) — persistent, consent-gated memory, human review, and retrieval before inference.
- [Web and Media Search](06-Web-and-Media-Search.md) — web, news, Wikipedia, images, video, music and audio.
- [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md) — local server and the experimental Ollama-compatible client interface.

## For developers and operators

- [Security and Privacy](08-Security-and-Privacy.md) — local data boundaries, network use and deployment warnings.
- [Developer Guide](09-Developer-Guide.md) — environment setup, optional dependencies, checks and tests.
- [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md) — universal model adapters, future planning integration and federation.
- [Troubleshooting](11-Troubleshooting.md) — common setup, server, Vulkan and search problems.
- [Glossary](12-Glossary.md) — key terms explained.
- [Engineering Reference Index](13-Engineering-Reference-Index.md) — deeper specifications and implementation notes.

## What is current, and what is future?

The current native reference is OLMo 3 1B Stage 4 Instruct, stored in SQLite and executed by SIFO's native runtime. On a compatible physical Vulkan GPU, Vulkan is mandatory for all model computation; CPU model inference is allowed only when no compatible physical Vulkan GPU exists. SQLite tensor reads and bounded host-RAM staging may use CPU, but RAM staging is only the transfer path into Vulkan, not CPU inference. Full device-resident tensors/KV-cache and end-to-end Vulkan attention/MLP/logits are still unfinished acceptance work. The SQLite-Git orchestration engine has deterministic no-model actions and a separate optional Ollama-compatible planner connector. Native OLMo inference does not require the stock Ollama daemon or llama.cpp.

The ambition to convert and run a broad range of language, vision, audio and multimodal models is a long-term architecture goal. Each model family requires its own importer, processor/tokenizer support, native operators and compatibility tests. The chat now supports multi-file uploads, SQLite-backed storage, document extraction and media previews. Full image, audio and video understanding still requires local processors and compatible native models.

Read [Why SIFO Is Different](14-Why-SIFO-Is-Different.md) for the full explanation. The wiki content lives in this repository's `wiki/` directory and is versioned alongside the code. GitHub's separate Wiki repository is enabled but has not yet been initialised; see the root [README](../README.md) for that publishing detail.
