# Project Overview

## What is SIFO?

SIFO is an experimental local-first AI platform. It is designed to manage model data, run inference locally through its own runtime and provide a browser-based interface with separate web and media search tools.

The current branch is centred on the **OLMo 3 1B Stage 4 Instruct** checkpoint. SIFO imports the checkpoint into SQLite and executes it through a SIFO-owned native runtime. The project also contains model package and client-compatibility work intended to make SIFO easier to integrate with other applications.

SIFO is not a cloud AI service, a renamed Ollama distribution or a claim that every available model can already run on any computer.

## What users can try in this branch

| Capability | Current description |
|---|---|
| Local AI chat | Browser interface served by SIFO's local HTTP process. |
| Native model storage | Model tensors, tokenizer/config assets and integrity metadata are stored in SQLite. |
| Native CPU generation | The project has a SIFO-owned OLMo 3 CPU generation path and a repository acceptance workflow. |
| Vulkan compute | Vulkan is used for dense matrix multiplication; the complete OLMo 3 graph is not yet GPU-executed. |
| Web and news search | Direct search is handled by external search providers, separately from the model prompt. |
| Wikipedia lookup | English and Indonesian Wikipedia searches use the public MediaWiki search API alongside web search. |
| Image search | Validated images are collected, deduplicated and packaged into a verified archive. |
| Video search | YouTube-oriented result cards with official embeds and paginated results. |
| Music and audio search | Discovery across supported public media providers, subject to provider availability and embedding rules. |
| API compatibility | An experimental SIFO-owned subset of the Ollama HTTP protocol is available to compatible clients. |
| Portable model package | The repository includes import/export support for the SIFO `.sifomodel` package format. |

External search requires internet access. Provider availability, rate limits, redirects and embedding permissions can affect results.

## Why the design uses SQLite and Git

SIFO deliberately gives different jobs to different tools:

- **SQLite** stores model tensor data, manifests and runtime records that need structured access.
- **Git** tracks source code, schemas, policies, manifests and reproducible engineering changes.
- **The filesystem** holds the SQLite database, temporary files, logs and user-selected workspaces.

Large model weights and runtime databases should not be committed to Git.

## What SIFO does not promise yet

- Full GPU inference across every OLMo 3 operator.
- A verified minimum RAM/VRAM requirement or a universal performance guarantee.
- Production-grade multi-user hosting or public-internet deployment.
- Full Ollama API compatibility.
- Support for every model architecture or every model file found online.
- A complete federated multi-database, multi-repository Model Council.
- A fully operational third-party skill marketplace.

Some of these items appear in design documents and the roadmap. They are not current working features merely because their architecture is described.

## Project maturity

Treat SIFO as an engineering preview. Test on a machine you control, keep backups of important data and do not expose the local server to untrusted networks.

For detailed status, read [Inference and Architecture](05-Inference-and-Architecture.md), [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md) and [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md).
