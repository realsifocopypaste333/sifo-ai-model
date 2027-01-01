# Building SIFO from Scratch: A Practical Engineering Walkthrough

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

This guide explains how to reproduce the current SIFO engineering baseline from a clean checkout, how its main subsystems fit together, and how to extend the implementation without confusing completed code with future design goals.

It is written for developers who want to understand **how SIFO is built**, not only how to install the finished application.

> **Scope and status:** SIFO is an experimental engineering preview. The current native reference path is OLMo 3 1B Stage 4 Instruct. This guide describes the code and commands in the repository branch named `sifo-native-ai-002`. It does not claim that every model family, full-GPU inference, or raw image/audio/video understanding is already implemented.

## 1. What you are building

SIFO is a local-first AI platform with several cooperating parts:

1. A **SQLite model store** for model identity, tensor metadata, tensor chunks, tokenizer/configuration assets, and integrity information.
2. A **checkpoint importer** that converts a pinned upstream checkpoint into the SIFO SQLite model store.
3. A **SIFO-native model runtime** that reads the SQLite checkpoint and executes the supported OLMo 3 graph.
4. A **local HTTP service and browser chat** that route requests to the native executor.
5. A **SQLite-Git orchestration engine** that stores typed workflow plans, task state, results, and audit events while invoking a restricted set of Git operations.
6. A **chat attachment subsystem** that stores original files in a separate SQLite database and extracts text from supported document formats.
7. A **developer and release workflow** with tests, validation, packaging, and an installer.

The important separation is:

~~~text
                    SOURCE CODE / POLICIES / TESTS
                                |
                                v
                              Git
                                |
                                v
Upstream checkpoint ---> importer and validation
                                |
                                v
                       SQLite model store
                                |
                                v
                    SIFO-native OLMo 3 runtime
                                |
                                v
                    SIFO local HTTP service
                                |
                    +-----------+-----------+
                    |                       |
                    v                       v
                Browser chat          Compatible clients


User task ---> typed planner ---> validation and approval
                    |                       |
                    v                       v
             SQLite orchestration <-----> restricted Git actions

User attachments ---> streamed SQLite attachment store
                           |
                           v
                local document extraction
                           |
                           v
                  supported chat context
~~~

SQLite stores and serves structured data. It does not perform neural-network mathematics. Git versions the software and engineering contracts. SIFO's runtime performs model execution.

## 2. Current implementation versus future goals

Keep this distinction visible whenever you plan work or write documentation.

| Area | Current implementation | Not yet established |
|---|---|---|
| Reference model | OLMo 3 1B Stage 4 Instruct | Universal support for arbitrary models |
| Model storage | SQLite tensor catalog, chunked payloads, assets, hashes | One-click conversion of every upstream model |
| Import | Pinned OLMo 3 Safetensors importer and complete-checkpoint validation | General importer for every architecture and format |
| Inference | CPU correctness/reference graph; Vulkan-required production inference on compatible GPUs | Full device-resident graph and transfer elimination |
| Vulkan | Mandatory compute backend for supported model operators on compatible GPUs | Complete device residency, GPU KV cache and no routine operator readback |
| Orchestration | SQLite records, deterministic planning, validated actions, explicit approval for writes | Fully SIFO-native model planner in every workflow |
| Chat | Local browser UI and local HTTP service | Production multi-user internet hosting |
| Attachments | Original-file storage, document extraction, media upload and preview | Raw image understanding, OCR, audio transcription, and video understanding |
| Model packages | Initial .sifomodel import/export | Universal compatibility across model families |

Do not use a roadmap page or an architecture proposal as proof that a feature is already available. A model is only supported at the level proven by its importer, runtime adapter, tests, and hardware validation.

## 3. Prepare a clean development machine

### 3.1 Supported environment

The repository's documented installation target is 64-bit Debian-based Linux. The current instructions cover Debian 12, Debian 13, and Debian Testing. Use Python 3.11 or newer.

Install the system tools:

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
~~~

Check versions:

~~~bash
python3 --version
git --version
curl --version
wget --version
~~~

The installer is intended to run as the normal desktop user. Do not run the SIFO installer with sudo. Use sudo only for installing operating-system packages.

There is no published universal minimum RAM or VRAM requirement. The installer checks disk space for its own download and assembly workflow, but that check is not a performance qualification.

### 3.2 Clone the development branch

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
~~~

Confirm the branch and working tree:

~~~bash
git status --short --branch
git branch --show-current
git log -1 --oneline --decorate
~~~

The branch should be named sifo-native-ai-002. Start work from a clean tree so later test failures and diffs can be attributed to your changes.

### 3.3 Create an isolated Python environment

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
~~~

Install the project in editable mode with the feature groups needed for broad development:

~~~bash
python -m pip install -e '.[dev,import,inference,server,vulkan,websearch,attachments]'
~~~

Editable mode means Python imports the code from the checkout. You can change source files and rerun commands without reinstalling the package after every edit.

The project is configured in pyproject.toml and uses Hatchling as its build backend. The base dependency list is intentionally empty; feature-specific dependencies are declared as optional extras.

### 3.4 Understand the optional dependency groups

| Extra | What it provides |
|---|---|
| import | Safetensors, NumPy, Zstandard, tokenizers, and Hugging Face download support |
| inference | NumPy, tokenizers, Zstandard, and Jinja template rendering |
| reference | Optional PyTorch and Transformers tools used for reference comparisons |
| server | FastAPI and Uvicorn for optional server integrations |
| vulkan | The Python wgpu backend used for Vulkan compute |
| websearch | DDGS, yt-dlp with its Deno extra, requests, and py7zr |
| attachments | PDF, spreadsheet, and presentation extraction libraries |
| dev | pytest and Ruff |
| training | Optional PyTorch, Transformers, PEFT, and Accelerate experiment tools |

Install only what your task requires. The end-user installer uses its own private virtual environment and installs the feature groups required by that installation route.

Check that the editable package and command are available:

~~~bash
python -c 'import sifo; print(sifo.__file__)'
sifo --help
~~~

## 4. Learn the repository layout before changing code

The most important locations are:

| Path | Responsibility |
|---|---|
| pyproject.toml | Package metadata, Python requirement, optional extras, CLI entry point, pytest and Ruff settings |
| src/sifo/cli.py | Command-line interface and command dispatch |
| src/sifo/storage/model_store.py | SQLite model schema, tensor insertion, chunk reads, hashes, and integrity helpers |
| src/sifo/importers/olmo3_safetensors.py | OLMo 3 checkpoint inspection, Safetensors import, assets, inventory, and integrity checks |
| src/sifo/model_setup_native.py | Pinned Hugging Face snapshot download and native SQLite import orchestration |
| src/sifo/runtime/sqlite_checkpoint.py | Read access to checkpoint metadata, tokenizer assets, tensors, and bounded tensor ranges |
| src/sifo/runtime/olmo3_native.py | OLMo 3 profile, tensor staging, bounded cache, and native model facade |
| src/sifo/runtime/olmo3_graph.py | CPU reference graph, transformer operators, attention, and KV-cache behaviour |
| src/sifo/runtime/vulkan_backend.py | Vulkan matrix multiplication backend |
| src/sifo/runtime/ollama_native_executor.py | Adapter from SIFO's native model graph to the service executor contract |
| src/sifo/runtime/ollama_native_bridge.py | Local HTTP service, browser chat routes, client-compatibility endpoints, search, and upload handling |
| src/sifo/runtime/webchat.py | Browser chat HTML and client-side interface |
| src/sifo/storage/attachment_store.py | Separate SQLite storage for uploaded originals and extracted text |
| src/sifo/orchestration/engine.py | SQLite-Git orchestration, allowlisted actions, validation, approval, and audit events |
| src/sifo/model_package.py | Portable .sifomodel package import/export |
| models/ | Checked-in model descriptors/manifests; not the large model weight database |
| policies/ | Default orchestration policy data |
| tests/ | Unit, integration, UI, importer, runtime, and acceptance-support tests |
| scripts/acceptance/ | Full-checkpoint acceptance tooling |
| packaging/ | End-user installation, start, stop, status, logs, and uninstall scripts |
| wiki/ | Version-controlled user and developer documentation |
| docs/ | Detailed engineering contracts and design notes |
| .github/workflows/ | Continuous integration and checkpoint parity workflows |

A good change normally touches one implementation module, its focused test, and the relevant documentation page. Avoid making a large cross-subsystem change before understanding its data contracts.

## 5. Build the SQLite model store

The model store is the foundation of the current native checkpoint path. Its implementation is in src/sifo/storage/model_store.py.

### 5.1 Define the data model

The current schema uses four core tables:

| Table | Role |
|---|---|
| model_store_meta | Stores the model-store schema version |
| models | Model ID, upstream repository, immutable revision, license, manifest, and creation time |
| tensors | Tensor name, dtype, shape, layer index, byte length, chunk count, and full-tensor SHA-256 |
| tensor_chunks | Ordered payload chunks, raw size, codec, per-chunk checksum, and BLOB data |

A tensor is not stored as one enormous BLOB. Its raw bytes are split into independently addressable chunks. The default model-store chunk size is 4 MiB, and callers can configure it.

### 5.2 Establish database safety rules

The current model store applies several important rules:

1. Create the parent directory before opening a new database.
2. Enable SQLite foreign-key enforcement.
3. Use a bounded busy timeout for concurrent access.
4. Use WAL journal mode for the store.
5. Validate the schema marker before modifying an existing non-empty database.
6. Reject an unknown schema version instead of silently rewriting it.
7. Keep model IDs and tensor names unique within their intended scope.
8. Use explicit transactions for related metadata and payload changes.

These rules protect the integrity of an existing model database. Do not remove the read-only preflight or replace strict schema validation with automatic acceptance of unknown layouts.

### 5.3 Insert tensor data incrementally

The public storage design accepts byte iterables rather than requiring every caller to build a complete model-sized buffer first.

The insertion path should:

- accept bytes-like chunks;
- split input at the configured chunk boundary;
- compute a SHA-256 digest for each stored chunk;
- compute a whole-tensor digest across the logical tensor stream;
- optionally compress individual chunks;
- persist tensor shape, dtype, layer index, length, and chunk count;
- commit a consistent tensor record only after its data is written successfully.

When extending this code, preserve bounded-memory behaviour. Do not read every tensor in a checkpoint into one Python bytes object just to pass it to SQLite.

### 5.4 Read and verify tensor data

The runtime needs more than a basic SELECT. It needs verified stream access and bounded random access.

The model store and checkpoint layer provide the basis for:

- listing tensor metadata without loading payloads;
- reading a tensor as a stream of verified chunks;
- reconstructing a tensor where the caller explicitly needs it;
- reading a bounded byte range or matrix row range;
- validating chunk and whole-tensor integrity.

Corruption must fail visibly. Do not return unverified bytes to a compute operator.

### 5.5 Test the model store before building the runtime

Start with the focused test:

~~~bash
pytest -q tests/test_model_store.py
~~~

The test suite should cover initial schema creation, schema-version rejection, model registration, tensor round trips, chunk ordering, compression, checksums, range reads, and corruption handling. Add a regression test whenever a storage invariant changes.

## 6. Import a real pretrained model into SQLite

The current reference importer is architecture-specific and is located in src/sifo/importers/olmo3_safetensors.py.

### 6.1 Pin the source before downloading

The current reference checkpoint is:

- Repository: ArchSpace-Collection/OLMo3-1B-stage4-instruct
- Model ID inside SIFO: olmo3-1b-stage4-instruct
- Pinned source revision: 927c7e727f830e647007195de7c3cdb6508b5d87

The revision is an immutable 40-character Hugging Face commit. A branch name such as main is not sufficient provenance for a reproducible import.

Model weights and model cards may have separate licensing terms from the SIFO software. Record and review the model's own license before redistributing imported weights or a package containing them.

### 6.2 Inspect the source files

The importer expects a compatible OLMo 3 checkpoint snapshot and supporting files such as:

- config.json;
- tokenizer.json and tokenizer-related metadata;
- the Safetensors weight shard or shards;
- the weight index when the checkpoint is sharded;
- upstream SHA256SUMS for the complete verified import;
- additional configuration or tokenizer assets included in the snapshot.

Do not mix shards from different revisions. Keep each immutable source snapshot in its own cache directory.

### 6.3 Use the native setup command

With the development extras installed, use the native setup command:

~~~bash
sifo model-setup-native-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --download-cache "$HOME/.local/share/sifo/downloads/huggingface" \
  --model-id olmo3-1b-stage4-instruct \
  --revision 927c7e727f830e647007195de7c3cdb6508b5d87 \
  --chunk-bytes 4194304 \
  --read-bytes 4194304
~~~

This route uses Hugging Face Hub tooling to resolve and download the pinned snapshot, then calls the OLMo 3 importer and performs the required completeness and verification checks.

The command refuses to replace an existing model ID in the selected database. If you need to experiment with a different revision or import, choose a separate model ID or database path. Do not delete or overwrite a verified checkpoint just to retry a development experiment.

The default database used by the installed application is:

~~~text
~/.local/share/sifo/models/olmo3-native.sqlite3
~~~

### 6.4 Import an already downloaded snapshot

If a complete compatible snapshot already exists on disk, the lower-level importer command can be used:

~~~bash
sifo model-import-olmo3 \
  --source-dir /path/to/pinned/OLMo3-1B-stage4-Instruct \
  --revision 927c7e727f830e647007195de7c3cdb6508b5d87 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --chunk-bytes 4194304 \
  --read-bytes 4194304
~~~

Use the exact revision that matches the local files. Complete imports require the upstream checksum manifest and required checkpoint assets. If the import is incomplete or a checksum does not match, fix the source snapshot rather than bypassing verification.

### 6.5 How the importer protects correctness

The importer does more than copy files:

1. It validates the expected immutable revision.
2. It reads and validates Safetensors headers before processing tensor payloads.
3. It enumerates the tensor inventory and identifies the relevant layer index from the checkpoint tensor names.
4. It streams or slices tensor data using bounded reads.
5. It preserves tensor dtype and shape metadata.
6. It stores model assets, configuration, tokenizer material, and provenance.
7. It records file and tensor hashes.
8. It checks the upstream checksum manifest for required files.
9. It validates that the imported checkpoint contains the expected model components.

BF16 tensor payloads are stored as opaque little-endian bytes during import. The importer does not need to convert an entire BF16 checkpoint into NumPy arrays just to store it.

Run the importer tests:

~~~bash
pytest -q tests/test_olmo3_importer.py tests/test_olmo3_checkpoint.py
~~~

## 7. Reopen and inspect a SQLite checkpoint

The checkpoint reader is in src/sifo/runtime/sqlite_checkpoint.py.

It separates storage from execution. Its responsibilities include opening the model record, loading configuration and tokenizer assets, listing tensor metadata, streaming verified tensor chunks, decoding supported tensor dtypes, and reading bounded matrix row ranges.

Inspect the imported model:

~~~bash
sifo model-info-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct
~~~

Run the full SQLite integrity verification:

~~~bash
sifo model-verify-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct
~~~

The verification command should return a JSON result with an explicit successful integrity status. Do not treat the existence of a database file or a non-zero tensor count as proof that the model is complete.

## 8. Implement the native OLMo 3 runtime

The native reference runtime is deliberately architecture-aware. It does not infer model behaviour from the filename or assume that every transformer is interchangeable.

### 8.1 Validate the model profile

src/sifo/runtime/olmo3_native.py builds an OLMo 3 profile from the checkpoint configuration. It validates:

- model type and architecture;
- layer count and hidden dimensions;
- attention heads and key/value heads;
- head dimension and sliding-window size;
- maximum context;
- RMS normalization epsilon;
- per-layer attention schedule;
- Q/K normalization requirements.

A configuration that does not match the implemented graph must fail closed. Do not silently adapt an incompatible checkpoint by guessing tensor names or dimensions.

### 8.2 Bound tensor memory

The SQLite-native model facade stages tensors from the checkpoint into a byte-bounded least-recently-used cache. Large projections can be read in row tiles rather than requiring one eager full-matrix allocation.

This is an out-of-core design, not a claim that total model memory becomes zero. The runtime still needs memory for activations, temporary matrix tiles, the KV cache, decoded tensors, SQLite page cache, and any GPU buffers.

Tune limits using measured peak memory on real hardware. Do not publish a universal RAM or VRAM requirement based only on the number of model parameters.

### 8.3 Implement the correct graph

src/sifo/runtime/olmo3_graph.py contains the CPU reference graph and attention/cache operations. The implementation follows the selected checkpoint's actual model contract, including its attention schedule, normalization, positional encoding, MLP, residual paths, and cache behaviour.

The current profile validates a 3:1 sliding-window/full-attention layer schedule and the selected OLMo 3 configuration requirements. The graph also validates the specific activation and positional-encoding configuration it implements.

The general engineering order should be:

1. Read the exact upstream config and tokenizer.
2. Validate all tensor names, shapes, dtypes, and tied-weight rules.
3. Implement small reference operators and unit tests.
4. Implement a complete CPU forward path.
5. Validate prefill and autoregressive decode separately.
6. Validate tokenizer-backed text generation.
7. Compare native intermediate outputs and logits to a trusted reference.
8. Only then optimise memory and device execution.

A tensor stored in SQLite is not an inference engine. A successful matrix multiplication test is not a complete transformer. A hidden-state test is not proof of generated text. End-to-end acceptance must generate tokens from the imported checkpoint.

### 8.4 Run the CPU reference test (or no-Vulkan hardware fallback)

After a verified model is present:

~~~bash
sifo model-generate-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --prompt "Explain what SQLite is in simple terms." \
  --max-tokens 128 \
  --context-tokens 2048 \
  --backend vulkan
~~~

The CPU graph is a correctness reference and may run production inference only when no compatible physical Vulkan GPU exists. On Vulkan-capable hardware, use Vulkan for inference; do not use CPU to bypass a missing kernel or memory-admission failure.

The command exposes controls such as maximum new tokens, temperature, top-k, top-p, seed, context length, tensor cache size, and backend selection. Record the exact command and environment when reporting a result.

### 8.5 Require Vulkan for production inference on Vulkan-capable hardware

The current Vulkan implementation is in src/sifo/runtime/vulkan_backend.py and uses wgpu with a Vulkan backend. It performs actual GPU buffer uploads, compute dispatch, and readback for dense matrix multiplication.

The current boundary is important:

- dense matrix multiplication can be accelerated through Vulkan;
- attention and softmax remain on the host;
- RoPE and other positional handling remain on the host;
- normalization and KV-cache bookkeeping remain on the host;
- the complete OLMo 3 graph is not yet executed on the GPU.

Auto mode must choose Vulkan whenever a compatible physical Vulkan GPU is available. CPU model inference is allowed only when no such GPU exists. If a detected Vulkan GPU cannot initialize or a required operator/allocation fails, return a clear error instead of falling back to CPU.

Do not use CPU model inference as the default on machines with a compatible Vulkan GPU. Do not let the application install, replace, or reconfigure system Vulkan drivers as a side effect.

Run the backend and graph tests on a machine with a supported driver, and report skipped hardware tests as skipped—not as successful GPU validation.

## 9. Serve the model through SIFO

The local service is assembled in src/sifo/runtime/ollama_native_bridge.py and uses the native executor to connect HTTP requests to SIFO's own graph.

Start it directly from the development environment:

~~~bash
sifo ollama-native-serve \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --host 127.0.0.1 \
  --port 11435 \
  --backend cpu
~~~

The service binds to localhost by default. Open this address on the same machine:

~~~text
http://127.0.0.1:11435/
~~~

The browser interface is served by the SIFO process. The same service exposes an experimental subset of the Ollama HTTP protocol for client compatibility.

The compatibility protocol is not the inference engine. SIFO routes requests to the injected SIFO-native executor; it does not start or modify the stock Ollama daemon. Not every Ollama endpoint or feature is supported.

Keep the server on 127.0.0.1 unless you have deliberately designed and reviewed a secure remote-access arrangement. Do not expose an experimental local service directly to the public internet.

## 10. Build the SQLite-Git orchestration subsystem

The orchestration engine lives in src/sifo/orchestration/engine.py.

Its database is separate from the model database. The default location is:

~~~text
~/.local/share/sifo/orchestration.sqlite3
~~~

The engine stores:

- registered repository paths and names;
- workflow run requests and planner identity;
- validated plan JSON;
- task sequence, arguments, state, and approval requirement;
- task results and errors;
- audit events and timestamps.

### 10.1 Understand the action boundary

The current action set is intentionally limited.

Read-only repository actions include status, diff, log, and branches. Read-only SQLite actions include listing tables, inspecting schema, and running a single SELECT or CTE under query restrictions.

Repository write actions include creating a branch, staging validated repository-relative paths, and creating a commit. These actions require explicit approval through the approval-and-execution path.

The engine does not expose arbitrary model-generated shell commands, force-push, hard reset, branch deletion, git clean, or write-capable SQL as orchestration actions.

### 10.2 Try deterministic planning without an AI planner

Register a repository:

~~~bash
sifo orch repo add "$HOME/project/sifo-ai-model"
sifo orch repo inspect "$HOME/project/sifo-ai-model"
~~~

Create a read-only plan:

~~~bash
sifo orch plan \
  --repo "$HOME/project/sifo-ai-model" \
  --request "check repository status"
~~~

The returned JSON includes a run ID. Inspect it:

~~~bash
sifo orch run show RUN_ID
~~~

A plan is persisted before it is executed. Read-only operations can be executed by the approval command when the run is in the planned state; mutating tasks are marked as requiring explicit approval.

~~~bash
sifo orch run approve RUN_ID
~~~

Replace RUN_ID with the actual value returned by the plan command. Do not paste the literal placeholder.

### 10.3 Keep the optional planner separate

If the --model option is supplied to the orchestration plan command, the current implementation uses an optional Ollama-compatible endpoint to generate typed actions. That planner integration is separate from SIFO-native OLMo inference.

If your requirement is to run the native OLMo inference path without Ollama, do not pass --model to the orchestration planner. Use deterministic planning for the supported simple intents until a fully SIFO-native planner is implemented.

Read [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md) before extending the action vocabulary or approval policy.

## 11. Add the chat attachment subsystem

Chat attachment storage is implemented separately from the model store in src/sifo/storage/attachment_store.py. The HTTP upload and download routes are implemented in the native service bridge, and the browser controls are in src/sifo/runtime/webchat.py.

The default attachment database is:

~~~text
~/.local/share/sifo/attachments.sqlite3
~~~

The attachment store:

1. validates the filename and supported media category;
2. streams original bytes into bounded SQLite BLOB chunks;
3. calculates a file SHA-256 digest;
4. stores conversation-scoped attachment metadata;
5. extracts text locally for supported text and office/document formats;
6. preserves the original file so it can be downloaded later;
7. exposes preview and deletion operations through the chat interface.

The original-file chunk size is 256 KiB. The current interface allows up to 8 files per upload request and up to 12 files per conversation. There is no fixed application byte quota per file, batch, or conversation; practical capacity is limited by available storage.

The parser has independent safety bounds. Automatic extraction reads at most a 64 MiB input window, extracted text is capped, and compressed document expansion and archive entry counts are bounded. A larger original remains stored in full but is not automatically extracted into chat context.

The current OLMo 3 reference model is text-focused. Images, audio, and video can be attached and previewed, but raw visual/audio/video understanding, OCR, audio transcription, and timestamp-aware video analysis are not implemented. Do not describe upload support as full multimodal comprehension.

Run the focused attachment and UI tests:

~~~bash
pytest -q \
  tests/test_attachment_store.py \
  tests/test_ollama_native_bridge.py \
  tests/test_webchat_ui.py
~~~

See [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md) for the supported file types and processing boundaries.

## 12. Understand model packages

The SIFO portable package implementation is in src/sifo/model_package.py. A .sifomodel package is an interchange/export format for SIFO-managed models.

The package contains a manifest, SQLite tensor shard data, and integrity information. The manifest records model identity, upstream provenance, architecture, tensor inventory, assets, and declared runtime requirements.

Example export:

~~~bash
sifo model-export-sifo \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --output ./olmo3-stage4.sifomodel
~~~

Example import into a separate database:

~~~bash
sifo model-import-sifo \
  --db "$HOME/.local/share/sifo/models/imported.sqlite3" \
  --package ./olmo3-stage4.sifomodel
~~~

Use the package verifier and importer rather than manually copying database rows. Checksums detect corruption; they do not prove the identity of the publisher. See [Model Storage and Packages](04-Model-Storage-and-Packages.md).

## 13. Add web and media search carefully

The direct search implementation is part of the service bridge. The websearch extra supplies DDGS, yt-dlp, Deno integration, requests, and py7zr.

Search is a separate network operation. It is not the native model executor, and search results are not silently inserted into the model prompt. Provider rate limits, blocked requests, network availability, and media embedding policies can affect the result.

When changing this subsystem:

- validate user input and provider URLs;
- keep result data separate from model prompt data unless a clearly specified feature requires otherwise;
- handle provider errors and empty result sets;
- avoid logging credentials or private query data unnecessarily;
- test pagination and malformed results;
- do not claim the service is offline when a feature requires an external search provider.

Read [Web and Media Search](06-Web-and-Media-Search.md) for its current behaviour.

## 14. Build and test the end-user installer

The root install.sh is a small entry point that delegates to packaging/install.sh.

The current installer:

1. requires a normal, non-root user;
2. checks the repository checkout and Python 3.11+;
3. checks for Python, curl, and wget;
4. creates the SIFO user data directories;
5. inspects the latest GitHub Release metadata;
6. checks the exact numbered model-part inventory and free disk space;
7. creates a private Python virtual environment under the SIFO data directory;
8. installs the required optional dependency groups;
9. downloads model release parts resumably;
10. checks each downloaded part's size and SHA-256;
11. assembles the SQLite database through a temporary file;
12. runs the OLMo 3 integrity verifier;
13. installs user-level start/stop/status/log shortcuts;
14. starts SIFO and attempts to open the local browser.

The installer downloads the prebuilt SQLite model database from GitHub Releases. It does not run the Hugging Face checkpoint importer during the normal prebuilt-release installation path.

Run it from a clean checkout as your normal user:

~~~bash
./install.sh
~~~

The installer performs a disk-space preflight before installing dependencies or downloading model parts. The exact required space comes from the current release asset sizes; do not rely on an old hard-coded estimate.

To test changes to the installer, validate every shell script:

~~~bash
find . -type f -name '*.sh' -not -path './.git/*' -print0 |
  while IFS= read -r -d '' script; do
    echo "Checking $script"
    bash -n "$script"
  done
~~~

Do not test an uninstall or purge path against a directory containing personal model data. The normal uninstall preserves the model database and attachments; the explicit purge operation is destructive.

## 15. Run the project quality gates

Run the full Python test suite:

~~~bash
python -m pytest -q
~~~

Compile the source and training code:

~~~bash
python -m compileall -q src training
~~~

Run the same targeted Ruff validation used by the current CI workflow:

~~~bash
python -m ruff check --select E4,E7,E9,F \
  src/sifo/runtime/ollama_native_bridge.py \
  src/sifo/storage/attachment_store.py \
  tests/test_attachment_store.py \
  tests/test_ollama_native_bridge.py \
  tests/test_web_search.py \
  tests/test_webchat_ui.py
~~~

Run focused tests while iterating:

~~~bash
pytest -q tests/test_model_store.py
pytest -q tests/test_olmo3_importer.py tests/test_olmo3_checkpoint.py
pytest -q tests/test_olmo3_native.py tests/test_olmo3_graph.py
pytest -q tests/test_orchestration.py
pytest -q tests/test_attachment_store.py tests/test_ollama_native_bridge.py tests/test_webchat_ui.py
~~~

For the optional Transformers reference comparison, install the reference dependencies and run:

~~~bash
python -m pip install -e '.[dev,reference,inference]'
python -m pytest -q tests/test_olmo3_reference_parity.py
~~~

The reference comparison is a separate validation step. A test skipped because the hardware or optional dependency is unavailable is not a successful hardware test.

The CI workflow is defined in .github/workflows/ci.yml. Read it before changing test commands or claiming that a new subsystem is covered by continuous integration.

## 16. A disciplined order for building a new subsystem

When reproducing SIFO or extending it, use the following implementation sequence:

### Stage A — Write the contract first

Define the inputs, outputs, persistent state, error cases, safety constraints, and compatibility requirements. Identify which behaviour is implemented now and which behaviour is a proposed extension.

### Stage B — Build the smallest testable storage layer

Implement schema versioning, transactions, integrity checks, bounded input/output, and failure recovery before adding UI or model logic.

### Stage C — Build an importer or adapter

Pin upstream provenance. Validate configuration and file inventory. Convert source data into the internal representation without losing shape, dtype, or identity information. Make interruption and corruption detectable.

### Stage D — Build a reference implementation

Use a clear CPU or deterministic reference path first. Test operators independently, then test a complete end-to-end operation using real checkpoint data.

### Stage E — Add optimised backends

Only add Vulkan or other accelerated paths after the reference path is correct. Compare outputs, test memory boundaries, handle device loss and fallback, and document exactly which operators are accelerated.

### Stage F — Add service and user interface

Expose narrow, typed endpoints. Validate input at the boundary. Keep storage, runtime and presentation layers separate. Add UI behaviour only after the API contract is tested.

### Stage G — Add operational controls

Provide status, logs, errors, integrity checks, recovery steps, and safe uninstall behaviour. Do not make destructive actions implicit.

### Stage H — Update the documentation and CI

Add focused regression tests, run the full suite, update the relevant wiki page and engineering references, then review the final diff before committing.

## 17. How to add another model family

Do not try to make the OLMo 3 graph accept an arbitrary transformer configuration.

A new model family needs its own compatibility work:

1. Inspect the exact upstream model revision and its license.
2. Parse and validate the model configuration and tokenizer or processor.
3. Define the architecture-specific tensor-name and tensor-shape mapping.
4. Import the tensors and supporting assets into the SIFO model store.
5. Record provenance, adapter version, tensor inventory, and hashes in a versioned manifest.
6. Implement a model-specific checkpoint reader if the layout requires it.
7. Implement a CPU reference graph with exact attention, normalization, positional encoding, residual, cache, and output semantics.
8. Add tests for tensor mapping and each operator.
9. Compare outputs and logits against a trusted upstream reference.
10. Add an accelerated backend only after CPU parity passes.
11. Run real end-to-end generation or task evaluation.
12. Mark the model only at the compatibility level actually proven.

The Universal Model Factory document describes the intended architecture-neutral manifest and adapter design. It is a long-term design contract; the current fully supported native reference remains OLMo 3 1B Stage 4 Instruct.

Read [Future Designs and Roadmap](10-Future-Designs-and-Roadmap.md) and [Universal Model Factory](../docs/UNIVERSAL-MODEL-FACTORY.md) before introducing a new architecture.

## 18. Data, Git, and safety rules

Keep source code and runtime data in their intended places.

**Commit to Git:**

- Python source code;
- tests and CI configuration;
- documentation;
- model descriptors and non-secret manifests;
- schema definitions and policy files.

**Keep out of Git:**

- SQLite model databases;
- uploaded attachment databases;
- raw model checkpoints and tensor shards;
- downloaded model release parts;
- Hugging Face caches;
- Python virtual environments;
- logs and temporary files;
- private conversation data;
- access tokens, passwords, private keys, or other secrets.

Use a feature branch for implementation. Inspect changes before staging:

~~~bash
git status --short
git diff --check
git diff
~~~

Stage only the intended files. Do not use destructive commands such as reset --hard, clean -fdx, or blanket deletion to resolve an ordinary development conflict. Back up local work before switching or rebasing branches.

## 19. Troubleshooting checklist

| Symptom | First checks |
|---|---|
| Python package cannot be imported | Activate .venv, confirm editable installation, inspect Python version and pip output |
| CLI command is missing | Reinstall editable package and run sifo --help |
| Native setup cannot download | Check internet, Hugging Face access, pinned revision, cache permissions, and available disk space |
| Import rejects the checkpoint | Confirm model repository, exact revision, config, tokenizer, shards, and SHA256SUMS |
| Existing model ID error | Use a separate database or model ID; native setup intentionally refuses silent replacement |
| Model verification fails | Preserve the database and download snapshot; inspect the integrity report before retrying |
| CPU generation fails | Verify model ID, checkpoint completeness, tokenizer asset, supported config, and context limit |
| Vulkan is unavailable | Run with --backend cpu first; check loader, driver, wgpu installation, and adapter availability |
| Browser cannot connect | Check sifo-status, sifo-logs, host, port, and whether another process is already listening |
| Document is stored but not extracted | Check parser dependency, file format, extraction bounds, and whether the PDF is scanned |
| Search returns no results | Check network access, provider availability, rate limits, and the websearch extra |

For more detailed operational recovery, see [Troubleshooting](11-Troubleshooting.md).

## 20. Recommended reading order

If you are new to the codebase, read these pages in order:

1. [Project Overview](01-Project-Overview.md)
2. [Why SIFO Is Different](14-Why-SIFO-Is-Different.md)
3. [Getting Started](02-Getting-Started.md)
4. [Model Storage and Packages](04-Model-Storage-and-Packages.md)
5. [Inference and Architecture](05-Inference-and-Architecture.md)
6. [SQLite-Git Orchestration](15-SQLite-Git-Orchestration.md)
7. [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md)
8. [Developer Guide](09-Developer-Guide.md)
9. [Engineering Reference Index](13-Engineering-Reference-Index.md)

The purpose of this guide is reproducibility: a developer should be able to start from a clean checkout, understand every major layer, run the current reference path, test changes, and know exactly where the current implementation ends and future work begins.
