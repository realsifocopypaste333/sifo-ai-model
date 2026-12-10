# SIFO AI Model

**An independent, adaptive, resource-aware, FLOSS artificial intelligence platform.**

SIFO AI Model is a standalone project to research and build an AI system composed of a neural runtime, cognitive orchestration, deterministic intelligence, externalized memory, a dynamic skill ecosystem, model tooling, and measurable learning workflows.

It is designed to work independently of Ollama while offering compatibility adapters where practical. External model runtimes and model weights are optional components—not the identity or the sole foundation of the project.

> **Project status:** Architecture and research planning. This repository does not yet contain a production AI runtime or a trained SIFO foundation model. Capabilities will be marked complete only after implementation and reproducible tests.

## Project goals

- Build a standalone SIFO runtime and native API.
- Support selected model backends through explicit adapters, including Ollama-compatible and OpenAI-compatible interfaces where technically feasible.
- Separate cognitive orchestration from neural inference.
- Use deterministic Python intelligence for tasks that do not require neural generation.
- Store long-term memory and knowledge outside the active model context.
- Provide versioned, permissioned, testable skills.
- Build a model factory for supported checkpoint inspection, conversion, quantization, validation, and packaging—including GGUF workflows where architecture and tooling support them.
- Research incremental learning and, over the long term, original neural architectures.
- Target an efficient 2 GB system-RAM operating profile for carefully selected inference and lightweight tasks. This is a constraint to benchmark, not a promise that every model or training workload can run in 2 GB.

## Core design

| Layer | Responsibility |
|---|---|
| Cognitive engine | Intent, planning, task graphs, routing, execution, verification |
| Neural engine | Model/runtime lifecycle, tokenization, inference, recurrent state and cache management |
| Python intelligence | Rules, symbolic tools, retrieval, math, code analysis, deterministic workflows |
| Memory and knowledge | SQLite-backed memory, searchable knowledge, provenance and versioned records |
| Skill ecosystem | Discoverable, permissioned, versioned capabilities with manifests and tests |
| Learning and training | Knowledge updates, incremental learning, adapters and optional training workers |
| Model factory | Model inspection, conversion, quantization, evaluation and registry |
| Resource manager | Memory, CPU, disk, concurrency and model lifecycle policies |
| API and adapters | SIFO Native API plus selected compatibility interfaces |

## Important boundaries

- GGUF is a model container format, not a universal guarantee that every architecture can be converted or executed by every runtime.
- Ollama compatibility is an adapter/compatibility goal; SIFO must not require Ollama to operate.
- Updating memory or knowledge is not the same as changing neural weights.
- Lightweight incremental learning is distinct from fine-tuning or pretraining.
- A 2 GB RAM profile will prioritize small quantized inference, disk-backed storage, compact context and on-demand modules. Full foundation-model training is out of scope for that profile.
- Git is for versioning selected project artifacts; SQLite is for transactional operational data.
- Security, data provenance, license compatibility and reproducible evaluation are mandatory.

## Documentation

- [Vision](docs/vision/README.md)
- [Architecture](docs/architecture/README.md)
- [Technical specifications](docs/specifications/README.md)
- [Development roadmap](ROADMAP.md)
- [Design decisions](docs/design-decisions/README.md)
- [Memory and knowledge](docs/memory/README.md)
- [Learning and training](docs/training/README.md)
- [Model factory and GGUF](docs/models/README.md)
- [Skill system](docs/skills/README.md)
- [Resource and 2 GB profile](docs/deployment/resource-profile-2gb.md)
- [Security](SECURITY.md)
- [Licensing](LICENSES/README.md)

## Development approach

The project begins with specifications, architecture decisions, interfaces and tests. Implementation proceeds in small independently verifiable stages. No subsystem should be represented as operational until it has working code, tests, documentation and measured resource usage.

## License

The software is licensed under **GNU AGPL-3.0-or-later**. Documentation is licensed under **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)**. Third-party models, datasets, libraries and assets retain their own licenses; see [LICENSES](LICENSES/README.md).

---

This project is independent of the separate `sifo-super-chat` application.
