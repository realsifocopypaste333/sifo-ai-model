# Engineering Reference Index

- [Building SIFO from Scratch](17-Building-SIFO-from-Scratch.md) — reproducible developer walkthrough for current implementation, subsystem boundaries, commands, tests and extension order.

For platform architecture, model orchestration and attachment flows, start with:
- [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md)
- [Why SIFO Is Different](14-Why-SIFO-Is-Different.md)
- [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md)

Wiki pages explain SIFO in a navigable order. This index connects readers to deeper engineering contracts and implementation notes. Treat forward-looking documents as design contracts unless implementation and tests prove the feature.

## Runtime, model and architecture

- [Architecture](../docs/ARCHITECTURE.md)
- [OLMo inference status](../docs/OLMO-INFERENCE.md)
- [Inference pipeline](../docs/INFERENCE-PIPELINE.md)
- [OLMo 1B import](../docs/IMPORT-OLMO-1B.md)
- [OLMo 1B SQLite pipeline](../docs/OLMO-1B-SQLITE-PIPELINE.md)
- [SQLite OLMo checkpoint](../docs/SQLITE-OLMO-CHECKPOINT.md)
- [Adaptive runtime](../docs/ADAPTIVE-RUNTIME.md)
- [Memory budget](../docs/MEMORY-BUDGET.md)

## Storage, data and model packages

- [Data model](../docs/DATA-MODEL.md)
- [SQLite schema](../docs/SQLITE-SCHEMA.md)
- [SQLite-Git orchestration](../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Tiered storage and memory](../docs/TIERED-STORAGE-AND-MEMORY.md)
- [SIFO model format and Ollama bridge](../docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md)
- [LiteSQL AI integration](../docs/LITESQL-AI-INTEGRATION.md)

## Search, API and integration

- [Direct search](../docs/DIRECT-SEARCH.md)
- [Ollama compatibility](../docs/OLLAMA-COMPATIBILITY.md)
- [Ollama integration](../docs/OLLAMA-INTEGRATION.md)
- [OLMo 3 model notes](../docs/models/OLMO3-1B-OLLAMA.md)

## Extensibility and future architecture

- [Universal Model Factory](../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Federated orchestration and Model Council](../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Skill and plugin system](../docs/SKILL-PLUGIN-SYSTEM.md)

These documents describe architecture contracts and future direction. Do not use them as proof that every described subsystem is implemented.

## Vulkan and GPU engineering

- [Vulkan GPU-Resident Inference: Engineering Contract and Acceptance Plan](../docs/VULKAN-GPU-RESIDENT-ACCEPTANCE.md)
- [Vulkan shader specification](../docs/VULKAN-SHADER-SPEC.md)
- [Vulkan–SQLite runtime](../docs/VULKAN-SQLITE-RUNTIME.md)
- [GPU-resident inference wiki chapter](23-Vulkan-GPU-Resident-Inference.md)

## Operations and project tracking

- [Operations notes](../docs/OPERATIONS.md)
- [Audit fixes](../AUDIT-FIXES.md)
- [Project roadmap](../ROADMAP.md)
- [Security policy](../SECURITY.md)

## Reading order

1. [Project Overview](01-Project-Overview.md)
2. [Getting Started](02-Getting-Started.md)
3. [Inference and Architecture](05-Inference-and-Architecture.md)
4. [Vulkan GPU-Resident Inference](23-Vulkan-GPU-Resident-Inference.md)
5. [Model Storage and Packages](04-Model-Storage-and-Packages.md)
6. Read the relevant engineering specifications above.
