# Inference and Architecture

## High-level design

SIFO separates source control, model storage, runtime state and user-facing access.

~~~text
Browser / compatible client
          |
          v
      SIFO HTTP service
          |
          v
   SIFO request routing
          |
          v
 Native OLMo 3 inference
       /          \
 CPU reference   Vulkan compute
       \          /
          v
  SQLite model tensors
~~~

This is a conceptual view of the current local model path, not a claim that every proposed subsystem is already complete.

## What belongs where

| Layer | Responsibility |
|---|---|
| Git | Source code, schemas, manifests, policies, tests and engineering history. |
| SQLite | Model tensor chunks, tensor metadata, tokenizer/config assets, integrity records and runtime data. |
| Filesystem | SQLite database files, temporary artifacts, logs and user workspaces. |
| SIFO service | Local HTTP endpoints and the request path to the native runtime. |
| Browser | The chat interface and browser-local conversation/preferences data. |

Model weights and large runtime databases should not be committed to Git.

## Selected model

The current native target is the **OLMo 3 1B Stage 4 Instruct** checkpoint from `ArchSpace-Collection/OLMo3-1B-stage4-instruct`.

The project imports its BF16 Safetensors weights and related assets into SQLite. The selected architecture is OLMo 3's causal language model architecture; it must not be confused with the repository's legacy OLMo-1 engine.

Model configuration details that the runtime must preserve include:
- the repeating sliding-window/full-attention schedule;
- a 4,096-token sliding window for sliding-window attention layers;
- the checkpoint's positional-encoding behaviour;
- the exact tokenizer and chat template;
- the model's context and cache semantics.

The specific checkpoint revision, assets and tensor inventory are part of the model provenance and verification process.

## Native execution

The native generation path reads model data from SQLite in bounded pieces rather than treating Git as a model-weight store. The runtime includes a bounded tensor cache and OLMo 3-specific graph operations.

The repository's current README reports that the native SQLite-backed CPU generation path has passed its configured full-checkpoint acceptance workflow. This is a meaningful engineering milestone, but it is not equivalent to production qualification or a guarantee of a particular response quality, speed or memory footprint on every computer.

## CPU and Vulkan boundaries

CPU is the reference execution path. The optional Vulkan backend currently accelerates **dense matrix multiplication**. Other OLMo 3 graph work—including attention, RoPE/position handling, normalization and KV-cache operations—still runs on the CPU.

Therefore:
- SIFO is not yet a full-GPU OLMo 3 runtime.
- Vulkan support depends on the operating-system loader and GPU driver.
- A Vulkan-capable device does not imply that every model operation runs on the GPU.
- The project has not published a verified universal minimum RAM/VRAM requirement.
- A 2 GB RAM + 2 GB VRAM device is an engineering target to measure, not a guarantee.

On Debian, the documented Vulkan diagnostics include installing the system loader/tools and checking `vulkaninfo --summary`. See the troubleshooting page before changing GPU drivers.

## Request and prompt handling

Normal conversation is routed to the model. Explicit web and media search commands are routed to their dedicated providers and returned as separate results. SIFO's search implementation deliberately avoids silently inserting search result content into the model prompt.

The browser interface currently stores conversations and display preferences in browser-local storage. This is separate from the SQLite model database and is not cross-browser or server-side AI memory.

## Architecture references

For lower-level design contracts, see:
- [Model Storage and Packages](04-Model-Storage-and-Packages.md)
- [HTTP API and Client Compatibility](07-HTTP-API-and-Client-Compatibility.md)
- [Developer Guide](09-Developer-Guide.md)
- The source design notes in [docs/](../docs/), including architecture, inference, storage and Vulkan runtime documents.
