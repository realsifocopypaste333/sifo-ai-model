# SIFO Wiki

Welcome to the technical documentation for **SIFO**, an experimental local-first AI platform.

This wiki is written for both curious users and developers. Start with the overview if you are new; use the engineering pages when you need installation, runtime, storage, API or troubleshooting details.

## Start here

- [Project Overview](01-Project-Overview.md) — what SIFO is, what it can do today and what it cannot yet promise.
- [Getting Started](02-Getting-Started.md) — the shortest supported route to a first local chat.
- [Installation and Operations](03-Installation-and-Operations.md) — prerequisites, disk checks, lifecycle commands and uninstall behaviour.

## How SIFO works

- [Architecture and Inference](05-Inference-and-Architecture.md) — SQLite storage, Git responsibilities, the OLMo 3 runtime and CPU/Vulkan boundaries.
- [Model Storage and Packages](04-Model-Storage-and-Packages.md) — model provenance, tensor storage, integrity checks and .sifomodel packages.
- [Web and Media Search](06-Web-and-Media-Search.md) — web, news, Wikipedia, images, video, audio and pagination.
- [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md) — local server, API routes and the experimental Ollama-compatible interface.

## For developers and operators

- [Security and Privacy](08-Security-and-Privacy.md) — local data boundaries, network use and deployment warnings.
- [Developer Guide](09-Developer-Guide.md) — environment setup, optional dependencies, checks and tests.
- [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md) — proposed model factory, orchestration, skills and federation.
- [Troubleshooting](11-Troubleshooting.md) — common setup, server, Vulkan and search problems.
- [Glossary](12-Glossary.md) — key terms explained.\n- [Engineering Reference Index](13-Engineering-Reference-Index.md) — deeper specifications and source engineering notes.

## Documentation principles

1. **Describe what exists, not only what is planned.** Proposed designs are labelled as proposals.
2. **Keep capability claims narrow.** Protocol compatibility is not the same as full compatibility; a successful smoke test is not production qualification.
3. **Treat the selected model and project software separately.** Model weights, licenses and upstream provenance do not become SIFO-authored merely because SIFO imports them.
4. **Prefer reproducible instructions.** Commands and requirements should match the current branch.

The wiki content lives in this repository's `wiki/` directory and is versioned alongside the code. GitHub's separate Wiki repository is enabled but has not yet been initialised; see the root [README](../README.md) for that publishing limitation.
