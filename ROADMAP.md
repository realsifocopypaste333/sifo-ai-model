# SIFO Model Plan — Pretrained Model → Full SQLite Extraction → Active Orchestration → Ollama

## Absolute scope

This project uses an already-pretrained, already-instruct model. **No training, fine-tuning, LoRA, SFT, adapter training, or custom weight learning is part of this plan.** Do not spend effort building training pipelines.

The required result is one complete, reproducible pipeline:

1. Obtain the complete pretrained source checkpoint. Prefer the original complete Safetensors/PyTorch repository with all shards and assets. If a complete compatible source checkpoint is unavailable, use an already-built pretrained GGUF.
2. Extract **every part** of the selected model into SQLite, without skipping or losing any tensor or model asset.
3. Make SQLite-Git Orchestration an active agent system that uses the pretrained model for reasoning and SQLite/Git for persistent state, tools, workflows and controlled execution.
4. Run the same pretrained model through the user's existing Ollama installation. Ollama receives a verified GGUF exported from SQLite because stock Ollama does not load tensors directly from SQLite.

No model substitution, partial extraction, placeholder weights, randomly initialized tensors, or claims of completion without end-to-end tests.

## Model acquisition — complete pretrained source first, GGUF fallback

Primary candidate:
- Repository: `ArchSpace-Collection/OLMo3-1B-stage4-instruct`
- Variant: OLMo 3 1B Baseline — Stage 4 Instruct SFT
- Format advertised by its model card: BF16 Safetensors
- Architecture: `Olmo3ForCausalLM`

Required selection procedure:
- [ ] Inspect the actual repository, model card, license, immutable revision, architecture and all file listings.
- [ ] Confirm every weight shard and its index are present; verify total shard sizes and hashes.
- [ ] Confirm tokenizer, tokenizer configuration, vocabulary/merges if applicable, special tokens, chat template, generation configuration and model configuration are present.
- [ ] Prefer this full source only if the exact files and architecture are supported by the import/export chain.
- [ ] If the source is missing, incomplete, inaccessible, incompatible, or cannot be converted faithfully, select a **ready-made pretrained GGUF** of the same model/variant where available. Verify publisher, provenance, quantization, architecture support, license and hashes. Never silently switch to a different model.
- [ ] Pin source repository and immutable revision (or exact GGUF file hash) in a model manifest.
- [ ] Download all required source files; support resume and retry. Verify every downloaded file before import.
- [ ] Keep source files and databases outside Git.

**Selection rule:** complete original pretrained source is preferred. A ready-made pretrained GGUF is the fallback. No training route exists in this plan.

## Full extraction — zero omitted model content

SQLite is the canonical, lossless model store. Extraction is not complete if it only stores a model card, config, tensor names, selected layers, or a subset of weights.

### If source is Safetensors / PyTorch checkpoint

- [ ] Import every shard and every tensor from the immutable source revision.
- [ ] Preserve exact tensor names, shape, dtype, layout and every numerical value.
- [ ] Import every relevant asset: model config, generation config, tokenizer files, tokenizer config, vocabulary/merges, special tokens, chat template, added tokens, processor files if present, and provenance/license metadata.
- [ ] Preserve shard index and original file hashes.
- [ ] Stream in bounded chunks; never require all model weights in RAM simultaneously.
- [ ] Store tensor chunks losslessly with per-chunk and whole-tensor checksums.
- [ ] Record import journal, source-to-SQLite mapping, counts, byte totals and resumable state.
- [ ] Verify exact tensor-name set, tensor count, shapes, dtypes, byte counts and checksums against source.

### If source is ready-made GGUF

- [ ] Parse the GGUF container completely, including header, version, all metadata key/value entries, tokenizer data, vocabulary, merges, token types, special token IDs, chat template, and every tensor descriptor.
- [ ] Extract **all tensor payloads**, not only tensors understood by an inference adapter.
- [ ] Preserve tensor names, GGML types, dimensions, offsets, alignment and exact raw tensor bytes. Do not silently dequantize or requantize during archival extraction.
- [ ] Preserve unknown/future metadata keys and unknown tensor types as raw typed records where possible; fail explicitly if any section cannot be understood or retained losslessly.
- [ ] Verify every tensor payload against the original GGUF byte range and compute independent checksums.
- [ ] Reconstruct a GGUF from SQLite and compare its semantic metadata and tensor payloads to the source. For lossless archival, tensor bytes must match exactly; container offsets may differ only if the rebuilt container is structurally valid and all tensor bytes are identical.
- [ ] Report source file bytes, extracted metadata entries, tensor count, tensor bytes, assets, unparsed sections and verification status. Acceptance requires zero unparsed sections and zero omitted tensors.

### Unified SQLite schema

- [ ] Store model identity, source provenance, immutable revision/file hash, license, format and quantization.
- [ ] Store all metadata as typed key/value records, retaining original serialized representation where needed.
- [ ] Store all tensors as records plus ordered, checksummed BLOB chunks.
- [ ] Store all non-weight assets as named binary/text assets with hashes and MIME/type information.
- [ ] Store source file/shard layout and source offsets for traceability.
- [ ] Store extraction/import/export manifests, migration versions and verification reports.
- [ ] Use atomic transactions/staging IDs: failed imports must never replace a verified model.
- [ ] Provide `model verify` that streams and verifies every tensor, every asset and the full model manifest without loading the whole model into RAM.
- [ ] Provide `model list`, `model inspect`, `model extract`, `model verify`, and `model rebuild` operations.

**Extraction acceptance gate:** source and SQLite must have matching complete tensor inventories and checksums; all assets and metadata must be accounted for; no skipped/unknown section is permitted to pass as success.

## Active SQLite-Git Orchestration — real agent behavior

The orchestration layer is not merely a prompt or a static JSON planner. The pretrained model is the reasoning engine; SQLite and Git provide persistent, inspectable operational machinery.

- [ ] Multi-turn conversation state: message history, session identity, context-window accounting, summarization/compaction and resume.
- [ ] Persistent memory: project facts, decisions, constraints, task context, references and provenance stored in SQLite with retrieval and update policies.
- [ ] Planning loop: understand request → clarify missing information → create plan → validate plan → execute permitted steps → inspect results → re-plan → verify completion.
- [ ] Tool registry: typed schemas, descriptions, versioning, permissions, timeouts, cancellation, retry policy and structured results.
- [ ] Git tools: inspect status/diff/log/branches; create branches; stage and commit only under explicit approval and repository policy.
- [ ] SQLite tools: inspect databases and schema; execute bounded read-only queries by default; write operations require explicit permission and transaction controls.
- [ ] Filesystem/project tools: scoped to registered workspace roots; path traversal and symlink escape protection; no arbitrary shell execution.
- [ ] Task engine: dependency graph, queues, task state machine, checkpoints, resumability, failure handling, idempotency and bounded concurrency.
- [ ] Active execution cycle: tool results return to the model for interpretation; the model can choose the next allowed action until the goal is verified or clarification/approval is required.
- [ ] Human approval gates for destructive, external, credential, network, Git mutation and other sensitive operations.
- [ ] Audit trail: prompts/references, model/version, plans, tool calls, approvals, outputs, errors and state transitions.
- [ ] Retrieval: indexed project files, code symbols, SQLite records, prior task results and model/tool documentation.
- [ ] Agent reliability: structured output validation, bounded retries, malformed response recovery, loop detection, budget limits and explicit stop conditions.
- [ ] Tests for multi-turn tool loops, cancellation, recovery after restart, approval gates, malicious prompt/tool output and task completion verification.

Git versions source code, schema migrations, orchestration policies, tool definitions, workflows, skills and model manifests. SQLite stores the live model, sessions, memory, tasks, tool results, indexes and audit state. Large model files and runtime databases stay outside Git.

The model must never gain unrestricted shell access. “Active like a real AI” means a functioning observe/plan/act/observe loop with persistent state and tools, not unrestricted execution.

## Ollama execution — use the existing installation

Stock Ollama does not load a model directly from SQLite BLOB tables. The supported bridge is:

1. SQLite stores the complete extracted source/model representation as canonical data.
2. SIFO rebuilds/exports a GGUF from SQLite.
3. The exporter verifies the GGUF against the SQLite inventory and manifest.
4. Ollama imports that verified GGUF using its supported Modelfile/GGUF mechanism.
5. The user runs the model through the existing Ollama CLI/API.
6. SQLite-Git Orchestration calls the local Ollama API for model inference and handles persistent memory, tools, planning, task execution, validation and audit around it.

- [ ] Confirm the exact model architecture is supported by the chosen GGUF converter and installed Ollama/llama.cpp runtime.
- [ ] Implement complete SQLite-to-GGUF rebuild/export, preserving source tensor values and required tokenizer/chat metadata. If a quantized runtime derivative is needed, create it as a separate derivative with explicit quantization metadata; never replace the archival source.
- [ ] Verify exported GGUF structure, metadata, tensor inventory and checksums.
- [ ] Generate a Modelfile with the correct chat template, stop tokens, system profile and conservative context settings.
- [ ] Create a distinct Ollama model name; do not overwrite an unrelated model.
- [ ] Test `ollama show`, `ollama run`, and local API chat with multiple turns.
- [ ] Verify that responses are generated by the selected pretrained model, not a placeholder or another model.
- [ ] Verify `ollama ps` and runtime logs to establish actual Vulkan/GPU use. Never infer Vulkan use just because Ollama is installed.
- [ ] Connect the orchestration engine to the local Ollama API; verify a multi-step tool loop from user request through model planning, approved tool call, returned tool result and final model response.
- [ ] Preserve the user's existing Ollama/Vulkan installation. Do not reinstall, rebuild, restart, patch or reconfigure it as part of model preparation.

## Hardware and resource policy

- Target minimum inference device: 2 GB system RAM and 2 GB VRAM; more is acceptable.
- 4 GB system RAM is preferred. UMA is one shared physical pool, not RAM plus VRAM.
- Use a ready-made compatible quantized GGUF for the low-memory runtime if necessary. Keep the complete source or original GGUF archival copy intact in SQLite.
- Use small context, batch size 1 and measured GPU offload settings for constrained inference.
- Downloading, full extraction, lossless SQLite storage and GGUF conversion may require more disk and RAM than inference. Use streaming/chunking and temporary disk staging; do not pretend conversion has the same memory requirement as inference.
- Do not claim 2 GB hardware compatibility until a real prompt-generation test and peak RAM/VRAM measurement pass on that class of device.

## Explicitly out of scope

- Training from scratch.
- Fine-tuning, LoRA, SFT, adapters or optimizer/checkpoint training.
- Creating new model weights through training.
- Replacing the selected model with an unrelated model to make a demo pass.
- Treating partial metadata extraction as full extraction.
- Treating a GGUF export as the SQLite canonical store.
- Claiming Ollama directly loads SQLite.
- Claiming Vulkan acceleration without checking the actual running process/device.

## Completion criteria

The project is complete only when all four outcomes are demonstrated:

1. A complete pretrained source or ready-made pretrained GGUF is pinned, downloaded and hash-verified.
2. Every metadata item, asset and tensor is extracted into SQLite, with a successful zero-omission integrity report and a verified rebuild/export.
3. SQLite-Git Orchestration performs a persistent multi-turn plan/act/observe/verify cycle using scoped tools, state, memory, approvals and audit records.
4. The exported GGUF runs in the user's existing Ollama; the model generates real multi-turn responses and successfully participates in the orchestration tool loop. Vulkan use is measured and reported separately.

Until these acceptance tests pass, mark the corresponding phase incomplete. Never substitute “download succeeded”, “database created”, “GGUF file exists” or “Ollama model created” for a verified end-to-end result.
