# SIFO Wiki

**Language:** [English](Home.md) · [Bahasa Indonesia](id/Home.md) · [README Indonesia](../README.id.md)

Welcome to the documentation for **SIFO — a native AI platform built around SQLite**.

SIFO's central idea is to own the model lifecycle: import and verify supported models, store model data in SQLite, persist orchestration in SQLite, version the platform through Git, and execute supported models through SIFO's own runtime.

The current implementation is an experimental OLMo 3 reference path. The long-term vision is a common foundation for many model families, each added through a validated importer and architecture adapter.

## Start here

- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md) — architecture, advantages and long-term model-conversion vision.
- [Project Overview](01-Project-Overview.md) — implemented features, limits and experimental status.
- [Getting Started](02-Getting-Started.md) — first local installation and chat.
- [Settings and Configuration](20-Settings-and-Configuration.md) — appearance, generation, memory, privacy, and Linux launcher settings.
- [Licenses and Third-Party Notices](21-Licenses-and-Third-Party-Notices.md) — AGPL, Python dependencies, model licenses, system packages, and outstanding compliance gaps.
- [Building SIFO from Scratch](17-Building-SIFO-from-Scratch.md) — code-oriented walkthrough from clean checkout through storage, model import, inference, orchestration, tests and packaging.
- [Continuous Learning and Knowledge Memory](18-Continuous-Learning-and-Knowledge-Memory.md) — opt-in, reviewed SQLite knowledge across Native Chat conversations.
- [Installation and Operations](03-Installation-and-Operations.md) — prerequisites, disk checks, lifecycle commands and uninstall.
- [Branching and Clean Synchronization](19-Branching-and-Clean-Synchronization.md) — active integration branch `sifo-ai-native-004`, local MATCH verification and safe updates.

## How SIFO works

- [Model Storage and Packages](04-Model-Storage-and-Packages.md) — SQLite tensor storage, model integrity and .sifomodel packages.
- [Inference and Architecture](05-Inference-and-Architecture.md) — native execution path, CPU/Vulkan boundaries and service routing.
- [Vulkan GPU-Resident Inference](23-Vulkan-GPU-Resident-Inference.md) — what GPU residency means, current status, streaming, KV-cache and acceptance gates.
- [P6-SOFTWARE: Mesa Vulkan Qualification](24-P6-Software-Vulkan-Mesa.md) — physical-GPU-first, Lavapipe/llvmpipe fallback policy, qualification evidence and remaining gates.
- [Real OLMo 3 Chat Runner — Vulkan Software Test](25-Real-OLMo3-Chat-Runner.md) — reproducible real-weight chat integration runner, Vulkan enforcement, output artifact and pass criteria.
- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md) — durable plans, task records, audit events and controlled Git actions.
- [Answer Orchestration and WikiPro](22-Answer-Orchestration.md) — fast direct answers, professional reference articles, evidence policy and response-quality evaluation.
- [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md) — file uploads, document extraction and media understanding roadmap.
- [Web and Media Search](06-Web-and-Media-Search.md) — web, news, Wikipedia, images, video, music and audio.
- [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md) — local server and experimental Ollama-compatible client interface.

## For developers and operators

- [Security and Privacy](08-Security-and-Privacy.md)
- [Developer Guide](09-Developer-Guide.md)
- [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md)
- [Troubleshooting](11-Troubleshooting.md) — setup, server, Vulkan and search diagnostics.
- [Glossary](12-Glossary.md)
- [Engineering Reference Index](13-Engineering-Reference-Index.md) — deeper specifications and implementation notes.

## What is current, and what is future?

The current native reference is OLMo 3 1B Stage 4 Instruct, stored in SQLite and executed by SIFO's native runtime. The runtime prefers a compatible physical Vulkan compute GPU; when none exists, it selects Mesa Lavapipe/llvmpipe as software Vulkan. It does not silently fall back to CPU model arithmetic. CPU remains available for SQLite tensor reads, bounded host-RAM staging, tokenization/control flow and independent reference tests. The current OLMo 3 DeviceTensor graph keeps activations, attention/MLP intermediates, KV cache, logits and sampling device-resident across dependent operators for the documented software-Vulkan scope. Physical-GPU qualification and Vulkan-max performance acceptance remain separate open gates. Read the [GPU-resident acceptance contract](../docs/VULKAN-GPU-RESIDENT-ACCEPTANCE.md) before treating any Vulkan milestone as complete.

The ambition to convert and run a broad range of language, vision, audio and multimodal models is a long-term architecture goal. Each model family requires its own importer, processor/tokenizer support, native operators and compatibility tests. The chat supports file uploads, SQLite-backed storage, document extraction and media previews; full image, audio and video understanding requires compatible local processors and models.

The wiki content lives in this repository's `wiki/` directory and is versioned alongside the code. GitHub's separate Wiki repository is enabled but has not yet been initialised; see the root [README](../README.md) for that publishing detail.
