# Engineering Reference Index

- [Building SIFO from Scratch](17-Building-SIFO-from-Scratch.md) — reproducible developer walkthrough of the current implementation, subsystem boundaries, commands, tests, and extension sequence.

For the platform's architectural rationale, orchestration model and attachment pipeline, start with:
- [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md)
- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md)
- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md)


The wiki pages explain SIFO's behaviour in a navigable, user-friendly order. This index links to the repository's deeper engineering contracts and implementation notes.

The original `docs/` files are retained so existing source links and references remain stable. They are technical references, not beginner onboarding pages. Treat forward-looking documents as design contracts unless their implementation and tests confirm the feature.

## Runtime, model and architecture

- [Architecture](../docs/ARCHITECTURE.md)
- [OLMo Inference Status](../docs/OLMO-INFERENCE.md)
- [Inference Pipeline](../docs/INFERENCE-PIPELINE.md)
- [Import OLMo 1B](../docs/IMPORT-OLMO-1B.md)
- [OLMo 1B SQLite Pipeline](../docs/OLMO-1B-SQLITE-PIPELINE.md)
- [SQLite OLMo Checkpoint](../docs/SQLITE-OLMO-CHECKPOINT.md)
- [Adaptive Runtime](../docs/ADAPTIVE-RUNTIME.md)
- [Memory Budget](../docs/MEMORY-BUDGET.md)

## Storage, data and model packages

- [Data Model](../docs/DATA-MODEL.md)
- [SQLite Schema](../docs/SQLITE-SCHEMA.md)
- [SQLite–Git Orchestration](../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Tiered Storage and Memory](../docs/TIERED-STORAGE-AND-MEMORY.md)
- [SIFO Model Format and Ollama Bridge](../docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md)
- [LiteSQL AI Integration](../docs/LITESQL-AI-INTEGRATION.md)

## Search, APIs and integrations

- [Direct Search](../docs/DIRECT-SEARCH.md)
- [Ollama Compatibility](../docs/OLLAMA-COMPATIBILITY.md)
- [Ollama Integration](../docs/OLLAMA-INTEGRATION.md)
- [OLMo 3 Model Notes](../docs/models/OLMO3-1B-OLLAMA.md)

## Extensibility and future architecture

- [Universal Model Factory](../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Federated Orchestration and Model Council](../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Skill and Plugin System](../docs/SKILL-PLUGIN-SYSTEM.md)

These documents describe architectural contracts and future directions. They must not be used as proof that every described subsystem is currently implemented.

## Vulkan and GPU engineering

- [Vulkan Shader Specification](../docs/VULKAN-SHADER-SPEC.md)
- [Vulkan–SQLite Runtime](../docs/VULKAN-SQLITE-RUNTIME.md)

## Operations and project tracking

- [Operations Notes](../docs/OPERATIONS.md)
- [Audit Fixes](../AUDIT-FIXES.md)
- [Project Roadmap](../ROADMAP.md)
- [Security Policy](../SECURITY.md)

## Read in this order

1. [Project Overview](01-Project-Overview.md)
2. [Getting Started](02-Getting-Started.md)
3. [Inference and Architecture](05-Inference-and-Architecture.md)
4. [Model Storage and Packages](04-Model-Storage-and-Packages.md)
5. The specialised engineering note you need from the lists above.
