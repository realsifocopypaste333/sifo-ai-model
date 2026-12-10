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

## Non-standard SQLite-Git Agent with Ollama as the inference engine

**Design principle:** SIFO is the custom system; Ollama is the model execution backend. Do not try to turn SQLite itself into an Ollama model format, and do not reduce SIFO to a normal Ollama Modelfile. The custom intelligence/agent behavior lives in the SIFO orchestration runtime around the pretrained model.

### Smart compatibility decision for this exact OLMo 3 model

1. Keep the complete pretrained source checkpoint and all original files.
2. Extract every tensor, metadata item and asset into SQLite as the canonical lossless archive.
3. Do not assume direct Safetensors import works: Ollama's documented Safetensors architecture list includes Llama, Mistral, Gemma and Phi-3, but does not list OLMo 3. Probe the user's installed Ollama version, but treat direct Safetensors import as unsupported unless a real test proves otherwise.
4. The current smart path for `Olmo3ForCausalLM` is the llama.cpp GGUF converter: its converter registers `Olmo3ForCausalLM` and maps it to the OLMo 2 GGUF architecture implementation. Pin a llama.cpp revision that contains this support and run architecture parity tests.
5. Build a **SQLite → temporary HF Safetensors export → llama.cpp GGUF conversion → Ollama** bridge. Reconstruct every original tensor and required HF asset from SQLite into temporary disk staging in bounded-memory fashion; run the converter on that reconstructed directory; verify the resulting GGUF metadata/tensor inventory and generation behavior. Do not read the original source directory as the conversion input after the SQLite archive has passed verification: SQLite must be the canonical source for rebuild.
6. If the exact pretrained source is unavailable/incomplete and a ready-made GGUF of the same exact model/variant is found, use that GGUF as the source instead; extract all metadata, tokenizer data, tensor descriptors and every tensor payload into SQLite, preserving unknown fields and raw tensor types. Search results currently establish the complete BF16 Safetensors source, not a ready-made GGUF for this exact 1B checkpoint, so do not silently substitute another OLMo variant.
7. Never claim compatibility based only on a file extension. Validate architecture, tokenizer, chat template, special tokens, tensor names/types, tensor values, and a real generation test.

Ollama documents model creation from GGUF and its API supports tool calls and JSON-schema structured output. The exact OLMo 3 GGUF must still pass compatibility testing against the user's installed Ollama version.

### SQLite is the complete model vault and active system state

SQLite stores:
- Complete model tensors and all tensor payload bytes, chunked and checksummed.
- All model metadata, tokenizer/vocabulary, special tokens, chat template, generation configuration and source assets.
- Model manifests, provenance, import/export history, hashes and verification reports.
- Agent conversations, long-term memory, project/repository indexes, plans, tasks, tool registry, task dependencies, execution checkpoints, results, approvals and audit trail.

Git versions:
- SIFO engine source, schema migrations, model manifests, agent/tool definitions, skills, policies, workflows, tests and reproducible build instructions.
- Never commit multi-GB model weights, live SQLite databases, secrets, caches or generated runtime blobs.

### Active agent loop — not just a static prompt

- [ ] Use Ollama's local `/api/chat` as the inference endpoint; preserve multi-turn message history from SQLite and manage context budgets/compaction.
- [ ] Implement model capability negotiation: native tool-call mode only when the selected model/runtime actually emits valid tool calls; otherwise use strict JSON-schema output and the same SIFO tool dispatcher.
- [ ] Define versioned tools with JSON schemas, typed inputs/outputs, scoped permissions, timeouts, cancellation and bounded retries.
- [ ] Implement the continuous observe → reason → plan → validate → act → observe → re-plan → verify loop. Tool results must be fed back to the model before it decides the next step.
- [ ] Keep task state, dependencies, progress, resumable checkpoints, memory and tool results in SQLite.
- [ ] Provide retrieval across project files, code symbols, repository state, previous work, SQLite data and registered skills.
- [ ] Support multi-agent roles as isolated profiles sharing the same permissioned tool registry and task database; coordinate through explicit task handoffs rather than uncontrolled parallel tool calls.
- [ ] Add structured-output validation, schema repair, loop detection, max-step/token/time budgets, context compaction and graceful clarification.
- [ ] Require explicit approval for destructive file operations, Git mutations, external network actions, credentials and other sensitive operations.
- [ ] No arbitrary shell access for model-generated plans. Use narrow typed executors and registered workspace boundaries.
- [ ] Test restart recovery, multi-turn memory, multiple tool rounds, invalid tool arguments, denied approvals, tool failures, cancellation and final-result verification.

### Register the runtime model in Ollama

- [ ] Implement an Ollama adapter that detects server version, available model-import mechanisms and architecture support.
- [ ] For direct Safetensors import, pass the complete model directory and required files using the documented Ollama create flow, only after compatibility preflight.
- [ ] For GGUF fallback, rebuild from SQLite or use the pinned ready-made GGUF; preserve split shard names and register every shard required by the model.
- [ ] Keep original pretrained source/GGUF immutable. Quantization, if needed for constrained inference, is a separately named runtime derivative; never replace the lossless archive.
- [ ] Generate the correct template/stop-token configuration from the source tokenizer/chat template. Do not blindly apply a generic chat template.
- [ ] Create a unique SIFO model tag and never overwrite unrelated Ollama models.
- [ ] Test model metadata, tokenizer behavior, stop tokens, multi-turn chat, structured JSON output and tool round-trips.
- [ ] Connect the active SIFO agent loop to that Ollama model and prove that it can call a permitted tool, consume the result, choose a next action and return a verified final answer.
- [ ] Check actual Vulkan usage with the running process/device telemetry; do not assume it from Ollama installation alone.
- [ ] Do not reinstall, rebuild, restart, patch or reconfigure the user's existing Ollama/Vulkan installation.

### Runtime compatibility and proof

- [ ] Maintain a compatibility report per exact model revision, Ollama version, import path, GGUF converter revision and quantization.
- [ ] Distinguish archive completeness from runtime compatibility: an unsupported tensor architecture may still be fully archived in SQLite, but must not be marked runnable in Ollama.
- [ ] Test the model with a known prompt and known tokenizer/chat-template behavior; record output, load errors, peak RAM/VRAM, context length and Vulkan offload.
- [ ] Test the SIFO tool loop with at least two sequential tool calls and a final response, persisting every transition in SQLite.
- [ ] Provide one SIFO command to inspect, verify, register, run and connect the selected model to orchestration. It must not change Ollama's global configuration.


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
- Treating Ollama's native tool calling as the whole agent system; SIFO owns persistent memory, orchestration, tools, state and verification.
- Claiming Ollama directly loads SQLite.
- Claiming Vulkan acceleration without checking the actual running process/device.

## Completion criteria

The project is complete only when all four outcomes are demonstrated:

1. A complete pretrained source or ready-made pretrained GGUF is pinned, downloaded and hash-verified.
2. Every metadata item, asset and tensor is extracted into SQLite, with a successful zero-omission integrity report and a verified rebuild/export.
3. SQLite-Git Orchestration performs a persistent multi-turn plan/act/observe/verify cycle using scoped tools, state, memory, approvals and audit records.
4. The complete pretrained model is rebuilt from SQLite into GGUF, registered in the user's existing Ollama and generates real multi-turn responses; it successfully participates in the SIFO orchestration tool loop. Vulkan use is measured and reported separately.

Until these acceptance tests pass, mark the corresponding phase incomplete. Never substitute “download succeeded”, “database created”, “GGUF file exists” or “Ollama model created” for a verified end-to-end result.
