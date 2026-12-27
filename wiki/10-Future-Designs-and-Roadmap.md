# Future Designs and Roadmap

This page separates current behaviour from the longer-term architecture described in the repository's engineering notes.

## Current branch priorities

The active branch is centred on:
- a SIFO-owned local service and browser chat;
- SQLite-backed OLMo 3 model storage;
- native CPU generation and full-checkpoint acceptance;
- limited Vulkan acceleration for dense matrix multiplication;
- direct web/news/image/video/audio search;
- an experimental Ollama-compatible client interface;
- portable `.sifomodel` import/export.

These are still experimental capabilities. Refer to [Project Overview](01-Project-Overview.md) and [Inference and Architecture](05-Inference-and-Architecture.md) for the current boundaries.

## Full Vulkan inference

The intended direction is a complete native graph across CPU and Vulkan, with correct implementations for attention, positional encoding, normalization, MLP operations, KV-cache handling and sampling-related graph work.

The current Vulkan implementation accelerates dense matrix multiplication only. Full-GPU inference, operator parity, robust device selection and measured memory budgets remain engineering work.

## Universal Model Factory

The design documents describe a versioned model manifest and adapter system that could support different model families and tasks. Potential future families include decoder-only language models, embedding/reranking models, encoder-decoder models, vision models, audio models and multimodal systems.

These family names are compatibility goals or examples, not a list of currently supported models. Each model needs a validated importer, tokenizer/processor, native graph, operator support, evaluation and hardware measurements before it can be described as supported.

## Model Council and federation

The longer-term architecture proposes a Model Council that selects among explicitly installed SIFO-managed models according to task, capabilities, measured resource budgets and policy.

It also describes multiple SQLite databases and Git repositories with registries, task state, model metadata, skills, storage policy and telemetry. The complete federated multi-database/multi-repository coordinator is not currently implemented. The repository remains a bootstrap project rather than the full set of independent services described in the target design.

## Skills and plugins

The skill/plugin design describes versioned capability packages with manifests, typed inputs/outputs, permissions, resource limits, provenance and sandboxing.

This is a technical contract and design direction. It should not be read as a claim that a public third-party plugin marketplace or fully sandboxed ecosystem is already available.

## Memory and storage management

The tiered-storage design proposes bounded memory caches, independently addressable tensor chunks, explicit cache budgets, checksum validation, admission control and measured resource telemetry.

A disk-backed model store does not eliminate the memory needed for active compute, activations or a KV cache. The 2 GB RAM + 2 GB VRAM figure in engineering notes is a target for measurement, not a guaranteed hardware requirement or compatibility promise.

## Ollama and other client protocols

SIFO aims to expose its own native model runtime through client-friendly protocol adapters. The current Ollama-compatible interface is an experimental subset. Full protocol coverage, token-by-token streaming, model lifecycle operations and additional client APIs require their own implementation and contract tests.

## How to read design documents

- [Universal Model Factory](../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Federated Orchestration and Model Council](../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Skill and Plugin System](../docs/SKILL-PLUGIN-SYSTEM.md)
- [Tiered Storage and Memory](../docs/TIERED-STORAGE-AND-MEMORY.md)
- [Hybrid Vulkan–SQLite Runtime](../docs/VULKAN-SQLITE-RUNTIME.md)
- [Engineering Roadmap](../ROADMAP.md)

A design document is a specification or proposal unless its implementation and acceptance tests demonstrate that the described behaviour exists.
