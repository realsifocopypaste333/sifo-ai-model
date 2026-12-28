# OLMo inference pipeline contract

Implementation status note: this contract was written before the native OLMo 3 CPU graph and token-generation path were added. The current branch includes a SIFO-native CPU execution path for the selected OLMo 3 model. This document defines the prefill/decode behavior and acceptance requirements; it is not a statement that every checkpoint, backend, or hardware target has passed production qualification. Vulkan acceleration remains limited to dense matrix multiplication. See the current Wiki and model-specific reference for the latest acceptance evidence.

## Prefill
1. Validate prompt plus requested generation against the pinned context.
2. Tokenize using assets from the same immutable checkpoint revision.
3. Embed every prompt token with correct positions.
4. Run every transformer layer using exact checkpoint attention, causal mask, normalization, residual and MLP semantics.
5. Populate per-layer KV cache for all prompt positions.
6. Apply final normalization and vocabulary projection; sample the first generated token.

## Decode
For each subsequent token, embed with its absolute position, run each layer against its existing KV cache, append that layer's new K/V, compute logits, sample, and stop on EOS/cancellation/context limit.

## Acceptance
Validate tensor names/shapes/layouts/dtypes against the pinned upstream implementation. Compare CPU operator outputs and logits before Vulkan. A hidden state is not generated text: acceptance requires tokenizer-backed autoregressive text generation using weights read from SQLite.

GPU cancellation must stop new dispatches and wait for submitted work before buffers are reused or freed. KV state is request-owned; model weights/pipelines are runtime-owned.
