# SIFO — Your AI, Running on Your Own Machine

**SIFO is an experimental, local-first AI platform built around open tools and transparent storage.** It brings a locally hosted AI chat experience together with direct web and media search, while keeping model storage and inference under SIFO's control.

> **Project status: experimental preview.** SIFO is actively being built and tested. It is not yet a production-qualified AI product, and some advanced features remain incomplete. The documentation explains what works today and what is still being developed.

<p align="center">
  <a href="https://github.com/realsifocopypaste333/sifo-ai-model/tree/sifo-native-ai-002/wiki"><strong>Explore the SIFO Wiki</strong></a> ·
  <a href="https://github.com/realsifocopypaste333/sifo-ai-model/issues"><strong>Ask a Question</strong></a> ·
  <a href="https://github.com/realsifocopypaste333/sifo-ai-model/actions"><strong>Build & Test Status</strong></a>
</p>

---

## Meet SIFO

SIFO explores a different way to build and run AI software: keep the model and its runtime under your control, use open formats and tools where practical, and make the system understandable rather than hiding everything behind a remote service.

With the current experimental build, you can:

- **Chat with a locally hosted AI model** through a browser-based interface.
- **Search the web and news directly** from the chat window.
- **Find images, videos, music and audio** without mixing search results into the AI model's conversation prompt.
- **Keep model data in SQLite** while Git tracks the software, schemas, manifests and engineering history.
- **Connect compatible clients** to SIFO's own experimental HTTP service.
- **Try optional Vulkan acceleration** for part of the native compute workload on supported systems.

SIFO's built-in search needs an internet connection. Local model inference is designed to run on your own machine; SIFO does not need a cloud AI API for that local inference path.

## Why SIFO is different

| Principle | What it means |
|---|---|
| **Local-first AI** | The model runs through the SIFO service on your computer instead of requiring a remote AI API. |
| **Open and inspectable storage** | SQLite stores model tensors and runtime metadata; Git versions source code and operational definitions. |
| **Separate search from chat** | Direct search results are displayed as their own results, not silently passed to the model as trusted facts. |
| **No takeover of Ollama** | SIFO runs its own service. Ollama-compatible clients can be pointed to SIFO explicitly; the installed Ollama service is not modified. |
| **Honest capability boundaries** | Experimental, planned and production-ready features are labelled separately. |

## Try it on Linux

The current installer targets 64-bit Debian-based Linux systems and requires Python 3.11 or newer. It checks the actual free space needed for the model download and SQLite assembly before installing dependencies.

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
./install.sh
~~~

After successful model verification, the installer starts SIFO and asks your desktop's default browser to open the local chat page:

**http://127.0.0.1:11435/**

To manage SIFO later:

~~~bash
sifo-start
sifo-status
sifo-stop
~~~

The installer does not enable automatic startup at login or boot. On a headless machine, it prints the local URL instead of opening a browser.

**New to SIFO?** Start with the [Getting Started guide](wiki/02-Getting-Started.md). For installation details, system requirements and recovery steps, see the [Wiki home](wiki/Home.md).

## What works today — and what is still experimental

The current branch focuses on the OLMo 3 1B Stage 4 Instruct model stored in SQLite and executed by SIFO's native runtime. The repository includes a native CPU generation path and a full-checkpoint acceptance workflow. Vulkan currently accelerates dense matrix multiplication; it does **not** yet run the complete model graph on the GPU.

The web interface, direct search routes, media result paging, model package tools and an Ollama-compatible HTTP subset are implemented as experimental capabilities. This does not mean every Ollama endpoint is supported, every hardware configuration is qualified, or every feature is ready for production.

Before using SIFO, please read:

- [Current capabilities and limitations](wiki/01-Project-Overview.md)
- [Security and privacy notes](wiki/08-Security-and-Privacy.md)
- [Runtime and model status](wiki/05-Inference-and-Architecture.md)

## Documentation

The technical documentation is organised as a browsable project wiki in this branch:

- [Wiki home and page index](wiki/Home.md)
- [Getting Started](wiki/02-Getting-Started.md)
- [Installation and operations](wiki/03-Installation-and-Operations.md)
- [Architecture and inference](wiki/05-Inference-and-Architecture.md)
- [Web and media search](wiki/06-Web-and-Media-Search.md)
- [HTTP API and client compatibility](wiki/07-HTTP-API-and-Client-Compatibility.md)
- [Security and privacy](wiki/08-Security-and-Privacy.md)
- [Developer guide](wiki/09-Developer-Guide.md)
- [Troubleshooting](wiki/11-Troubleshooting.md)
- [Glossary](wiki/12-Glossary.md)\n- [Engineering Reference Index](wiki/13-Engineering-Reference-Index.md)

> **About the Wiki:** GitHub's separate Wiki feature is enabled for this repository, but its standalone Wiki repository has not yet been initialised. The pages above are therefore maintained as a version-controlled wiki in the `wiki/` directory on this branch. This keeps the documentation browsable and reviewable without pretending that the separate GitHub Wiki has already been published.

## Contributing

SIFO is an evolving engineering project. Clear bug reports, reproducible test cases, documentation improvements and careful code reviews are welcome. Please include your Linux distribution, Python version, the command you ran and the relevant error output. Do not include passwords, access tokens, private keys or personal data.

See [Security Policy](SECURITY.md) for responsible vulnerability reporting.

## License

The project metadata declares **AGPL-3.0-or-later**. The selected model checkpoint and third-party components retain their own licenses and terms; check them separately before redistribution.
