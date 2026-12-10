# OLMo inference and Vulkan compute

## Runtime implementation

The runtime follows the original OLMo sequential block from the imported
checkpoint configuration: fused Q/K/V projection, configured RoPE, causal
single-token KV cache, scaled dot-product attention, residual connection,
pre/post normalization according to `norm_after`, SwiGLU MLP, final norm,
and tied or untied output projection. Unsupported checkpoint variants fail
explicitly instead of silently substituting another architecture.

The CPU path uses NumPy FP32 math with compact FP16 weight/cache storage. The
SQLite checkpoint reader decodes tensors chunk-by-chunk, and the engine keeps
a bounded LRU of layer tensors sized from currently available Linux RAM. KV
cache is preallocated to the request's actual prompt-plus-generation length.

## Install

CPU reference path:

```bash
python -m pip install -e '.[inference]'
```

Vulkan matmul path:

```bash
python -m pip install -e '.[vulkan]'
```

The Vulkan adapter uses wgpu-native with `WGPU_BACKEND_TYPE=Vulkan` scoped to
the SIFO process. The tiled WGSL kernel is compiled by wgpu-native for the
selected Vulkan device. It performs real buffer uploads, compute dispatch,
synchronization through queue submission, and readback. Matrix dimensions are
tiled to keep storage-buffer bindings bounded.

The current GPU backend accelerates matrix multiplication. RoPE, attention
softmax, KV-cache management, sampling, and orchestration still run on CPU.
The `auto` CLI mode currently selects Vulkan when adapter initialization succeeds;
it does not yet query VK_EXT_memory_budget or call AdaptiveRuntimeController.
Therefore `auto` is availability-based, not VRAM-budget-aware. Use `--backend
cpu` when you need a predictable low-VRAM run; use `--backend vulkan` only when
you explicitly want to require the GPU path.
This is a hybrid inference implementation, not a claim that the entire
transformer currently runs on the GPU. It does not modify the host's Vulkan
installation, ICD, drivers, environment files, or Ollama service.

## Generate

```bash
# Automatically prefer Vulkan; fall back to CPU if the optional backend is unavailable.
sifo generate --db ~/.local/share/sifo/models/olmo-1b.sqlite3 \
  --prompt "Explain SQLite in simple terms" --max-tokens 96 --backend auto

# Force the CPU reference implementation.
sifo generate --db ~/.local/share/sifo/models/olmo-1b.sqlite3 \
  --prompt "Hello" --max-tokens 32 --backend cpu

# Require Vulkan; fail instead of silently falling back.
sifo generate --db ~/.local/share/sifo/models/olmo-1b.sqlite3 \
  --prompt "Hello" --max-tokens 32 --backend vulkan
```

Sampling options include temperature, top-k, top-p, and seed. Batch size is
one. The runtime rejects requests that exceed the checkpoint context limit.

## Validation status and limits

The code path is implemented, but this repository update has not been run
against the user's actual imported checkpoint or Vulkan device. Reference
logit parity, end-to-end generation, shader compilation on target hardware,
peak RSS/VRAM, and tokens/second remain acceptance work. The 4 GB RAM + 2 GB
discrete-VRAM profile is a benchmark target, not a guarantee; the 2 GB RAM
profile is stretch-only. CPU mode can be very slow because weights are
retrieved from SQLite as layer tensors are reused. The Vulkan path accelerates
matmul but does not yet keep full layer weights resident on the device.

The inference extras include Zstandard because imported tensor chunks are
stored with Zstandard compression. Installing only NumPy and tokenizers is
not sufficient to read the imported SQLite model.

The existing Ollama/Vulkan installation is never installed, rebuilt,
reconfigured, or used as a hidden fallback.
