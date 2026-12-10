# Small-model runtime plan: OLMo 3 1B Instruct

## Goal
Evaluate the OLMo 3 1B Stage 4 Instruct checkpoint as an optional specialist model for SIFO workflows, then make it available through the user's already-installed Ollama runtime when the model format and license permit.

## Important status
This is an implementation plan, not a claim that weights have been downloaded, converted, imported, or tested. Model weights are not stored in this Git repository.

## Required pipeline
1. Confirm the exact upstream repository, revision, license, model card, tokenizer, and supported architecture.
2. Inspect available RAM, GPU/UMA memory, disk space, and the existing Ollama version using read-only commands.
3. Download the selected checkpoint to a user-chosen model cache only after explicit confirmation.
4. Validate all downloaded files and checksums; never commit model weights or caches.
5. Determine whether the checkpoint is directly supported by the installed Ollama version. If conversion is needed, use a documented, reproducible conversion path and preserve tokenizer/config metadata.
6. Create a local Ollama model definition under a new, clearly named tag. Do not overwrite an existing model.
7. Run a smoke test through the Ollama HTTP API, then test tool-use reliability separately.
8. Record model hash, source revision, conversion settings, quantization, context size, and measured RAM/VRAM/UMA use in a local manifest.
9. Provide an explicit rollback command that removes only the newly created model tag, never the Ollama installation.

## 2 GB resource floor
- 2 GB system RAM and 2 GB GPU/UMA are minimum target constraints, not a promise that this 1B checkpoint fits at every precision or context length.
- Prefer a compatible quantized artifact if available and license-compliant.
- Use conservative context length and one concurrent generation initially.
- Integrated graphics share system memory; do not count shared UMA twice.
- If measured free memory is insufficient, stop before model import/load and explain the constraint.

## Ollama safety contract
SIFO may query the existing local Ollama API and list models. It must not install, update, rebuild, restart, or rewrite Ollama/Vulkan configuration. Model import is a separate, user-approved action and must not replace existing tags.

## Acceptance criteria
- Exact source and license are documented.
- Artifact integrity is verified.
- Import succeeds without changing Ollama installation or Vulkan settings.
- Model responds through the local API.
- Resource usage is measured under a documented context size.
- No weights, credentials, or local cache enter Git.
