# SIFO Model Plan — Pretrained Model → Full SQLite Extraction → Active Orchestration → Ollama

## Absolute scope

This project uses an already-pretrained, already-instruct model. **No training, fine-tuning, LoRA, SFT, adapter training, or custom weight learning is part of this plan.** Do not spend effort building training pipelines.

The required result is one complete, reproducible pipeline:

1. Obtain the complete pretrained source checkpoint. Prefer the original complete Safetensors/PyTorch repository with all shards and assets. If a complete compatible source checkpoint is unavailable, use an already-built pretrained GGUF.
2. Extract **every part** of the selected model into SQLite, without skipping or losing any tensor or model asset.
3. Make SQLite-Git Orchestration an active agent system that uses the pretrained model for reasoning and SQLite/Git for persistent state, tools, workflows and controlled execution.
4. Run the same pretrained model through an isolated SIFO-managed Ollama integration that reads a SQLite-backed virtual GGUF view. Stock Ollama does not load SQLite BLOBs directly; the integration must add a model-provider/runner path without storing a persistent GGUF weight blob. The user's installed Ollama/Vulkan setup remains untouched.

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

## SQLite-native model with Ollama reading it as a virtual GGUF

**This is the required architecture. The model must remain outside GGUF.** SQLite is the only canonical model container. Do not permanently convert/export the model into GGUF, and do not use standard Ollama create-from-GGUF as the final integration because Ollama imports and stores the file as a model blob.

### Core design: SQLite-backed virtual GGUF (zero persistent GGUF copy)

1. Download the complete pretrained source checkpoint (prefer original full Safetensors; if unavailable, use an existing pretrained GGUF as the import source).
2. Fully extract every source component into SQLite: all tensors and exact values, all metadata, tokenizer/vocabulary, special tokens, chat template, configs, generation settings, assets, provenance and hashes.
3. Verify the SQLite model against the complete source inventory. No skipped tensors, metadata entries, unknown sections or unverified assets.
4. Build a read-only **virtual GGUF file view** backed directly by SQLite. It synthesizes the GGUF header, metadata, tensor descriptors and offsets from SQLite records. Tensor reads resolve directly to SQLite BLOB chunks; the system must not materialize a complete GGUF file.
5. Expose that virtual file to the inference loader using a seekable file interface. Prototype a FUSE mount first, but measure and test mmap/page-cache behavior, random reads, alignment, concurrency and large-file offsets. If FUSE mmap behavior is unsuitable, implement an in-process virtual file/provider in the runner instead.
6. Integrate this provider into a **small, maintained Ollama fork/patch**:
   - Add a SIFO SQLite model media type / manifest layer referencing the SQLite model ID and database path.
   - Teach Ollama model-store/import logic to recognize that layer without hashing/copying the database into an Ollama GGUF blob.
   - Teach the model runner launcher to open the SQLite-backed virtual GGUF view and pass its virtual path/provider to the GGUF runtime.
   - Keep the SQLite database as the model payload; Ollama manifests store only a reference/descriptor to it.
   - Handle database locking, read-only access, model lifetime, unload, process restart, missing DB, corruption and path permissions.
   - Do not modify the user's installed Ollama binary or Vulkan setup automatically; build/test this integration in an isolated SIFO-managed Ollama fork/runtime first.
7. The inference backend sees the same GGUF metadata/tensor interface it expects, while the actual bytes remain in SQLite. No persistent GGUF file is created. A temporary in-memory page cache is allowed; it is not a second model archive.

### RAM/VRAM behavior: demand-paged SQLite model, not full model loading

- [ ] Never read or copy the entire checkpoint into a RAM byte array at startup.
- [ ] Keep SQLite as the on-disk source of truth. Open it read-only for inference and fetch only the tensor chunks/pages requested by the runtime.
- [ ] Use a bounded, configurable page/tensor cache. Evict cold pages when memory pressure rises; do not pin the entire model with mlock.
- [ ] Keep only runtime-required working data resident: active tensor pages, compute buffers, KV cache, tokenizer/runtime state and the layers explicitly offloaded to VRAM.
- [ ] Prefer an inference-reader implementation that supports random-access tensor reads directly from SQLite. If the GGUF runtime requires mmap, implement and benchmark a demand-paged virtual-file bridge; do not assume FUSE automatically provides correct mmap semantics.
- [ ] Track and expose separately: SQLite page cache, OS file/page cache, process RSS, virtual address space, CPU tensor buffers, Vulkan VRAM weights, Vulkan compute buffers and KV cache.
- [ ] Enforce configurable RAM/VRAM budgets, small initial context and batch size, and graceful cache eviction. Report when the requested model/context cannot fit instead of silently exceeding the budget.
- [ ] Acceptance test: cold-start inference must not allocate or read the full model into process RAM; monitor RSS and page faults while generating tokens, and prove that only demanded pages/tensors become resident.
- [ ] Be explicit that demand paging reduces peak resident memory, not total model storage or compute requirements. If the model's active working set exceeds available RAM/VRAM, inference may be slow or fail; do not promise otherwise.

### Important technical truth / compatibility gate

Stock Ollama's documented create path for Safetensors/GGUF uploads expects file blobs and stores model layers in its own model store. Therefore the stock import route cannot satisfy the "no GGUF copy" requirement. A virtual file alone is also insufficient if standard Ollama create copies it. The Ollama store and runner must be extended to understand the SQLite-backed model provider.

The GGUF view is a compatibility protocol, not the storage format. The source model remains SQLite-native. The virtual reader must preserve exact tensor payload bytes/types from the chosen source; it must not silently quantize, dequantize or alter weights.

### Model acquisition and complete extraction

- [ ] Primary source: complete pretrained OLMo 3 1B Stage 4 Instruct BF16 Safetensors repository, pinned to immutable revision.
- [ ] If full source is unavailable/incomplete, choose an already-built pretrained GGUF of the same exact model/variant; never silently substitute another model.
- [ ] For Safetensors: import every shard, tensor, tokenizer/config/template/generation asset, source index and license/provenance file.
- [ ] For GGUF source: parse all header fields, all metadata key/values, tokenizer data, every tensor descriptor and every tensor payload byte range; preserve unknown keys/types and fail on unhandled content.
- [ ] Store exact raw tensor data in ordered SQLite BLOB chunks with per-chunk and whole-tensor checksums.
- [ ] Reconstruct the virtual GGUF header and tensor table from SQLite metadata; calculate aligned offsets without allocating full payload files.
- [ ] Verify virtual reads byte-for-byte against the original source payload for every tensor.
- [ ] Test random seeks and partial reads across chunk boundaries, alignment padding, first/last tensor, large offsets and concurrent reader processes.
- [ ] Provide integrity report: original bytes, SQLite bytes, metadata count, asset count, tensor count, tensor payload bytes, checksums and zero-unhandled status.

### Active SQLite-Git orchestration

SIFO is not a standard Ollama chat wrapper. Ollama is the pretrained model inference engine; SQLite-Git is the persistent active agent runtime.

- [ ] Ollama-compatible chat endpoint invokes the selected model using the SQLite-backed virtual GGUF loader.
- [ ] SQLite stores conversation history, memory, project/repository indexes, plans, tasks, dependencies, tool registry, execution checkpoints, tool results, approvals and audit history.
- [ ] Git versions engine source, schema migrations, policies, tools, skills, workflows and manifests. Model weights and live database stay outside Git.
- [ ] Implement observe → reason → plan → validate → act → observe → re-plan → verify as a continuous multi-turn loop.
- [ ] Tool calls use versioned JSON schemas, typed arguments/results, bounded retries, timeout/cancellation and scoped permissions.
- [ ] Tool outputs are fed back to the model so it can select subsequent actions, not just return one static plan.
- [ ] Include persistent memory retrieval, context budgeting/compaction, task scheduling, dependency graphs, restart recovery, idempotency and loop detection.
- [ ] Support multiple agent roles sharing controlled task/tool infrastructure.
- [ ] Require approval for destructive file operations, Git writes, credentials, external network actions and other sensitive operations.
- [ ] No arbitrary shell access; use constrained executors and registered workspace boundaries.
- [ ] Test multi-turn tool loops, memory persistence, restart recovery, denied permissions, corrupted SQLite chunks, concurrent reads and final-result verification.

### Ollama/Vulkan runtime acceptance

- [ ] Build an isolated Ollama integration branch with a SIFO SQLite model layer and SQLite-backed virtual GGUF reader.
- [ ] Register the model by SQLite database/model ID without creating a GGUF blob in Ollama storage.
- [ ] Run the exact pretrained OLMo 3 model through Ollama's API and CLI using the virtual provider.
- [ ] Prove that Ollama's runner reads tensor payloads from SQLite on demand.
- [ ] Prove no persistent GGUF file/blob exists after registration, model load, unload and restart.
- [ ] Verify tokenizer/chat template, multi-turn responses, context handling and stop tokens.
- [ ] Verify an end-to-end active SIFO tool loop with at least two sequential tool calls and persisted audit/task state.
- [ ] Measure actual RAM/VRAM and Vulkan offload; do not infer Vulkan use from configuration.
- [ ] Preserve the user's existing Ollama/Vulkan installation; do not replace or reconfigure it without explicit approval.

### Explicitly out of scope

- Training, fine-tuning, LoRA, SFT or adapter training.
- Permanent GGUF export as the model's runtime or canonical storage.
- Standard Ollama GGUF import as the final no-copy solution.
- Partial extraction, tensor omission, unknown-section discard or unverified conversion.
- Claiming success from a mounted filename alone; Ollama must actually generate tokens from SQLite-backed weights.

### Completion criteria

1. Full pretrained model is stored losslessly in SQLite with zero omitted tensors/assets/metadata.
2. SQLite-backed virtual GGUF passes byte-for-byte tensor read and GGUF parser tests without creating a full GGUF file.
3. Patched Ollama loads the SQLite model provider and generates real tokens without copying weights into its GGUF blob store.
4. The active SQLite-Git agent completes a persistent multi-turn tool loop through that Ollama model.
5. Vulkan, RAM and VRAM usage are measured on the actual target system. Until all gates pass, mark the work incomplete.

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
