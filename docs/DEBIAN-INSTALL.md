# Debian installation and operation

This guide targets Debian 12 (Bookworm) and Debian 13 (Trixie), x86-64.
Other Debian-derived systems may work, but are not currently qualified.
SIFO does not require Docker, system-wide Python packages, root execution, or
an Ollama daemon for its basic local orchestration and native primitive tests.

## 1. Get the source

Install Git if it is not already present, then clone the intended branch:

```bash
git clone --branch idtech4-sifo-adaptation --recurse-submodules \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
```

If the repository was cloned without submodules, initialize the pinned engine
source separately:

```bash
git submodule update --init --recursive
```

The id Tech 4 submodule is the official Doom 3 GPL source at the pinned commit
documented in [IDTECH4-PORTING.md](IDTECH4-PORTING.md). It is an upstream
reference/build target, not a dependency of the basic SIFO CLI.

## 2. Install Debian build and runtime dependencies

```bash
bash scripts/install-debian-deps.sh
```

The helper installs a C++17 compiler, Python 3 virtual-environment support,
SQLite development tools and Vulkan loader/development utilities. It does not
install or change proprietary GPU drivers, Ollama, model files, or system
services.

For an AMD or Intel GPU, ensure the correct Mesa Vulkan ICD is installed and
visible. For NVIDIA, use the supported Debian/NVIDIA driver and Vulkan ICD for
the installed GPU. Check detection with:

```bash
vulkaninfo --summary
```

If `vulkaninfo` is missing or reports no physical device, CPU-only SIFO
development remains possible. Do not interpret a Vulkan loader installation
as proof that the model runtime is using the GPU.

## 3. Create an isolated Python environment

SIFO requires Python 3.11 or newer. Use a virtual environment to comply with
Debian's externally-managed Python policy:

```bash
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev,import,inference]'
```

Optional extras:

- `.[reference]`: PyTorch and Transformers oracle for development parity
  tests. It is large and not required for ordinary CLI operation.
- `.[vulkan]`: Python Vulkan-prototyping dependencies. The native primitive
  test does not need this extra.
- `.[training]`: training/fine-tuning dependencies; not needed to run the
  local orchestrator.

Do not use `sudo pip` and do not install into Debian's system Python.

## 4. Build and test the native C++ runtime primitives

```bash
bash scripts/build-native-debian.sh
```

This compiles the clean-room C++17 bounded memory-budget and task-scheduler
primitives with release optimization (`-O3`) and runs their tests. The output
is written under the ignored `build/native/` directory.

The test currently proves bounded reservation accounting, RAII release,
high-water tracking, bounded worker scheduling, result delivery and exception
propagation. It does not yet prove SQLite tensor streaming, Vulkan resource
allocation, OLMo 3 execution, or 4 GB device qualification.

## 5. Initialize and run the SIFO local orchestrator

Activate the virtual environment whenever opening a new terminal:

```bash
cd sifo-ai-model
. .venv/bin/activate
sifo init
sifo doctor
sifo db-check
```

Expected behavior:

- `sifo init` creates the user's local state database under
  `~/.local/share/sifo/state.sqlite3`.
- `sifo doctor` reports Python/platform and checks whether an Ollama API is
  reachable. It is read-only and does not start or reconfigure Ollama.
- `sifo db-check` runs SQLite's integrity check on SIFO's state database.

Register and inspect a Git repository:

```bash
sifo orch repo add "$PWD"
sifo orch repo inspect "$PWD"
```

Create a persisted plan (planning only; this does not execute it):

```bash
sifo orch plan --repo "$PWD" \
  --request "Inspect the repository status and summarize uncommitted changes"
```

The planner can use a local Ollama model if explicitly configured with
`--model`; Ollama is an optional planner, not SIFO's model-inference engine.
Review a plan before approving it. Only the explicit
`sifo orch run approve RUN_ID` action executes approved typed operations.
The orchestrator does not run model-supplied shell commands.

## 6. Import and verify the pinned OLMo 3 checkpoint (optional)

This step downloads a multi-gigabyte model and needs substantial free disk
space, a reliable network connection and more memory than the base CLI. The
checkpoint is retained in SQLite; the original pinned BF16 source is not
silently quantized or overwritten.

```bash
sifo model-setup-native-olmo3
sifo model-info-olmo3
sifo model-verify-olmo3
```

The default database is
`~/.local/share/sifo/models/olmo3-native.sqlite3`. Use a separate database or
model ID for experiments. Do not delete an existing database to troubleshoot
an import; inspect the error and preserve the source data.

**Important:** successful import and integrity verification do not mean the
full 1B model is production-ready for inference. The experimental command is:

```bash
sifo model-generate-olmo3 \
  --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --prompt "Explain SQLite-Git orchestration" \
  --max-tokens 32 --context-tokens 256 --backend cpu
```

Use short test prompts first. Full-checkpoint generation, target-device
memory limits, production throughput and full Vulkan graph parity remain
qualification gates. A 4 GB RAM + 4 GB VRAM target is a design/benchmark goal,
not a claim that every model profile already fits.

The Ollama-compatible SIFO server is also experimental and must not be
advertised as production-ready until full-checkpoint generation and parity
gates pass. It listens on port 11435 by default and does not start or modify an
existing Ollama service.

## 7. Build the complete upstream id Tech 4 runtime (optional)

The upstream Doom 3 build is legacy 32-bit code and requires Python 2.7 and
SCons 2.5.1. Do not install Python 2.7 into Debian's system environment.
Use the repository's isolated CI workflow, which pins an Ubuntu 20.04 build
container and the upstream submodule commit:

```bash
git submodule status third_party/idtech4
```

On GitHub, open **Actions → id Tech 4 maximum native build** and inspect the
run for the current branch commit. The workflow compiles release targets for
client, dedicated server, base game, D3XP expansion, monolithic runtime and
demo, then verifies ELF files and SHA-256 checksums.

The build may not be runnable directly on modern Debian because the upstream
build system depends on obsolete Python 2.7/SCons and 32-bit development
libraries. CI is the reproducible build environment. Do not treat the game
binaries as SIFO AI components; SIFO adapts selected systems patterns in
separate native code. See [IDTECH4-PORTING.md](IDTECH4-PORTING.md).

## 8. Run the tests

```bash
. .venv/bin/activate
bash scripts/test-debian.sh
```

For the standalone C++ test without Python:

```bash
bash scripts/build-native-debian.sh
```

## 9. Data locations and uninstall

Default state and model data:

- State DB: `~/.local/share/sifo/state.sqlite3`
- Model DBs: `~/.local/share/sifo/models/`
- Hugging Face download cache: `~/.local/share/sifo/downloads/huggingface/`

The source checkout and virtual environment can be removed independently.
The commands above do not install a system service. Preserve or back up SQLite
databases before manually removing user data. No uninstall command in this
guide touches Ollama or GPU drivers.

## Troubleshooting

- **`externally-managed-environment`**: create and activate `.venv`; never
  use `sudo pip`.
- **`sifo: command not found`**: activate `.venv` and rerun
  `python -m pip install -e '.[dev,import,inference]'`.
- **No Vulkan device**: check `vulkaninfo --summary` and the vendor ICD.
  CPU tests remain available.
- **SQLite integrity error**: keep the database intact; run `sifo db-check`
  for the state DB and `sifo model-verify-olmo3` for the model DB.
- **Checkpoint import fails**: preserve the download cache and SQLite DB,
  capture the complete error and check available disk space. Do not delete or
  overwrite the database as a first troubleshooting step.
- **Native C++ compile fails**: confirm `c++ --version` supports C++17 and
  `build-essential` is installed.
