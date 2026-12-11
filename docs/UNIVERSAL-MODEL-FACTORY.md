# SIFO Universal Model Factory and Native Runtime

## Product rule

SIFO is a model platform, not an OLMo-only runtime. OLMo 3 Stage 4 is the first reference implementation and compatibility fixture. The same SIFO-owned import, storage, orchestration, execution, API, packaging and lifecycle must support additional pretrained model families through explicit architecture adapters.

There is no mandatory stock/default model. A deployment may contain zero, one or many SIFO-converted models. The user selects the model; SIFO must never silently substitute another model or call an external inference server/API.

## Universal pipeline

`source checkpoint -> inspect -> identify architecture -> validate license/provenance -> resolve adapter -> map tensors/assets -> SIFO Model IR -> chunked SQLite-Git storage -> native CPU/Vulkan execution -> SIFO APIs`

Supported source containers are input formats only. Safetensors, PyTorch state dictionaries, GGUF, ONNX and other formats do not become runtime dependencies or inference engines. Importers decode them into SIFO's internal representation. The original source and hashes remain traceable; quantized tensors are versioned derivatives.

## SIFO Model IR

Every imported model receives a versioned manifest containing:

- model identity, upstream repository and immutable revision, license and provenance;
- model family, architecture identifier/revision, task and modality;
- tensor names, shapes, dtypes, layouts, tied-weight rules and chunk hashes;
- tokenizer, vocabulary, merges, special tokens and chat/prompt templates when applicable;
- processor configuration for image/audio/video inputs when applicable;
- graph/operator requirements, positional encoding, attention masks, cache semantics and output heads;
- quantization recipe, calibration provenance if used, and source-to-derived tensor mapping;
- adapter version, minimum runtime ABI, supported devices and declared unsupported features.

The IR is architecture-neutral for metadata, storage and orchestration. It does not pretend all architectures share one transformer graph. Execution is selected by a versioned architecture/task adapter that compiles the validated model contract into SIFO's native graph IR.

## Architecture adapter families

Implement adapters incrementally, each with exact config validation, tensor mapping, tokenizer/processor integration, CPU reference graph, Vulkan kernels, parity fixtures and documented limitations:

1. Decoder-only causal language models (OLMo, Llama-like, Mistral-like, Qwen-like, Gemma-like, Phi-like, GPT-like families).
2. Encoder-only language models (BERT-like and embedding/reranking models).
3. Encoder-decoder sequence-to-sequence models (T5/BART-like).
4. Vision encoders and vision-language models (ViT/CLIP-like and multimodal chat models).
5. Audio encoders, speech recognition and speech generation models.
6. Diffusion and other non-autoregressive model graphs, only when their operator and memory requirements are implemented.

Names are examples of potential compatibility targets, not a claim that they are currently supported. Each concrete model/config revision must pass its own compatibility gate. Unknown architecture, missing operator, unsupported tokenizer/processor or incompatible tensor layout must fail closed with a precise report.

## SIFO Model Council

The Council routes among models that have been explicitly installed and registered as SIFO models. It may select a reasoning model, embedding model, reranker, classifier, vision model or speech model based on task, language, modality, quality and measured resource budget. Specialists are optional; there is no hidden external fallback. Multiple models share one resource scheduler and are loaded on demand, not all held in RAM/VRAM.

A specialist may be pretrained upstream, but after import it is a SIFO-managed model with its own manifest, adapter, storage, version, native execution path and evaluation record. Model provenance and license remain visible; SIFO must not falsely claim upstream weights were trained by SIFO. "SIFO model" means a model managed and executed through SIFO's format/runtime, not necessarily weights trained from scratch by SIFO.

## Storage and execution invariants

- SQLite-Git federated catalogs own model manifests, tensor chunks, provenance, caches, task state and evaluations.
- Git stores source, schemas, adapter code, policies and manifests; never commit model weights or runtime databases.
- Live tensors are independently addressable, checksummed chunks; 7-Zip is cold archive/transport only.
- CPU reference operators define correctness. Vulkan implementations must pass operator and end-to-end parity before being enabled.
- Bound RAM, VRAM, page cache, decoded tensor cache, activations and KV/state caches independently.
- No full-model eager load requirement. Streaming, demand paging, prefetch and eviction are controlled by measured budgets.
- 2 GB RAM + 2 GB VRAM is a constrained-device validation target, not a universal guarantee. Some models/architectures will require more resources or be rejected.
- SIFO exposes its own API. Ollama-compatible and OpenAI-compatible protocols are client interfaces only; SIFO never delegates inference to Ollama, llama.cpp or a third-party AI server.

## Compatibility levels

Every model is labelled separately:
- `inspected`: config, license and files parsed; no import claim.
- `importable`: source tensors/assets validated and converted to SIFO storage.
- `storage_verified`: tensor inventory and hashes verified after import/restore.
- `cpu_executable`: native CPU graph runs with reference parity.
- `vulkan_executable`: native Vulkan graph passes parity on declared device classes.
- `api_ready`: real prompts/tasks produce correct outputs through SIFO APIs.
- `production_qualified`: memory, latency, cancellation, recovery, security and packaging gates pass.

Never infer a higher level from a lower one. The compatibility matrix is generated from actual adapter tests and hardware evaluations, not marketing labels.

## Implementation order

1. Stabilize versioned Model IR and adapter registry; keep OLMo3 as the first adapter.
2. Complete one decoder-only native graph end-to-end, including tokenizer, prefill/decode and Vulkan parity.
3. Add architecture adapters one family at a time, starting with compact encoder/embedding and reranker models that can share the native operator library.
4. Add encoder-decoder, vision, audio and multimodal graphs with dedicated processors and kernels.
5. Expand the Council and compatibility matrix only as implementations pass acceptance gates.

The factory and registry are extensible; universal support is a long-term compatibility goal, not a claim that every model on the internet already runs.
