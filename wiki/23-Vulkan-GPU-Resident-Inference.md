# Vulkan GPU-Resident Inference

This chapter is the operator-facing overview of SIFO's Vulkan execution contract. For the complete engineering specification, test matrix and release gates, see [Vulkan GPU-Resident Acceptance](../docs/VULKAN-GPU-RESIDENT-ACCEPTANCE.md).

## Current status

**In progress — not yet accepted as a fully GPU-resident transformer.** The active development branch is `sifo-ai-native-004`. Device discovery, shader smoke tests, SQLite streaming and partial kernels are separate milestones. None alone proves end-to-end inference.

The active reference model is OLMo 3 1B Stage 4 Instruct. SQLite is the canonical model store.

## Mandatory backend rule

When a compatible physical Vulkan compute GPU exists, all model arithmetic must run on Vulkan. CPU model inference is allowed only when no compatible physical Vulkan GPU exists. Low VRAM, unsupported operators, failed allocations or runtime errors must stop inference with a clear error; they must never silently trigger CPU model arithmetic.

CPU may handle SQLite/file I/O, bounded host-RAM staging and decompression, tokenization, request control flow, logging and reference tests. Host staging is a data-transfer mechanism, not CPU inference.

## What full GPU residency means

- Weights are streamed from verified SQLite chunks into reusable Vulkan buffers.
- Embeddings and intermediate hidden states remain on the device.
- QKV, positional transforms, attention, normalization, residual paths, MLP and logits execute on Vulkan.
- KV-cache is allocated and maintained on the device across prompt prefill and token-by-token decode.
- Consecutive operators consume device buffers without routine host readbacks.
- Synchronization prevents reuse/free of resources still referenced by submitted GPU work.

Uploading weights or passing a shader smoke test is not sufficient. If normal inference copies activations to CPU between operators or performs transformer arithmetic on CPU, the GPU-resident gate is still open.

## Data path

```text
SQLite tensor chunks -> bounded RAM staging -> Vulkan upload
       -> device weights -> embedding -> transformer blocks
                              |             |
                              +-- KV-cache -+
       -> final norm/logits -> minimal output boundary -> text generation
```

The runtime must bound all read/decompression/cache/staging queues and apply backpressure. Each chunk is verified before upload. SQLite remains the source of truth; a parallel mmap sidecar must not become authoritative.

## Verification and acceptance

The release gate requires all supported OLMo operators on Vulkan, device-resident activations and KV-cache, no routine inter-operator readbacks, SQLite prompt-to-text generation, numerical parity, bounded memory, cancellation safety, and recorded performance on named hardware.

A smoke test is only a smoke test. Report separate states for device detection, shader smoke, individual operator parity, full graph execution and accepted GPU-resident inference.

See [Troubleshooting](11-Troubleshooting.md) for runtime diagnostics and [Engineering Reference Index](13-Engineering-Reference-Index.md) for related specifications.
