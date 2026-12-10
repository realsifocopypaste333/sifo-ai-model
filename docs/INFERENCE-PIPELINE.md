# OLMo inference pipeline contract

Only adaptive admission planning and matmul scratch estimation are implemented. No model generation is claimed.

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
