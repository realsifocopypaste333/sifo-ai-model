# SIFO Universal Model Factory and Native Adapter System

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

## Product rule

SIFO is a model platform, not a single-model runtime. It must be able to inspect, register, store and route many model families through SIFO-owned adapters and mandatory Vulkan operators whenever a compatible physical Vulkan GPU exists; CPU graph execution is a hardware fallback only when no such GPU exists. No model is silently substituted and no external inference server is used as a hidden fallback.

"Universal" describes the extensible inspection, contract, registry and planning system. It does **not** mean every architecture shares one graph or that every model already has a native implementation.

## Three distinct decisions

1. **Inspect:** identify the declared architecture, family, task and modalities from model configuration and file metadata.
2. **Resolve:** select one explicitly registered adapter whose exact contract accepts the model.
3. **Plan:** select the native Vulkan runtime on Vulkan-capable hardware, or the native CPU hardware-fallback runtime only when no compatible Vulkan GPU exists that declares the required operators, dtype support, runtime ABI, streaming behavior and safe memory budget.

A successful inspection is not adapter compatibility. Adapter compatibility is not executable inference. The factory reports these stages separately.

## Universal inspection

`sifo.model_factory.inspect_model_config()` and `UniversalModelFactory.inspect()` consume a Transformers-style JSON config plus optional source metadata. Detection uses `model_type`, `architectures`, and explicit nested sections such as `text_config`, `vision_config`, `audio_config`, `image_config` and `video_config`. It does not guess from a repository name, model card title or filename.

The current built-in recognition catalog groups known config identifiers into:

- decoder-only language models;
- encoder-only language models;
- encoder-decoder models;
- vision encoders;
- image/text dual encoders;
- audio models and audio-language models;
- vision-language and other multimodal models;
- diffusion components.

It infers a task only when a known architecture class or family gives sufficient evidence. Ambiguous or unknown configs remain `unknown` and carry warnings. The caller may supply an explicit architecture/family/task/modality override only after inspecting the source. The override is recorded as an inspection warning.

Inspection validates basic dimensional metadata, produces a stable SHA-256 fingerprint of the config, normalizes common source-format and dtype names, and warns when the upstream revision is not a 40-character immutable commit SHA. When a file list is supplied, it checks for recognizable tokenizer and processor assets. This stage reads metadata only; it does not load checkpoint weights or claim that tensor hashes have been verified.

Hugging Face model repositories commonly separate architecture metadata, sharded tensor indexes, tokenizer assets, generation settings and modality-specific processor files. A complete import therefore needs to inspect all relevant assets, not just `config.json`. See the [Hugging Face repository file guide](https://huggingface.co/docs/hub/transformers).


## Command-line inspection

Use the metadata-only command to inspect a local Transformers `config.json` before downloading or importing checkpoint weights:

```bash
sifo model-inspect-config \
  --config ./model/config.json \
  --model-id example/model \
  --source-format safetensors \
  --revision <40-character-hugging-face-commit-sha> \
  --license Apache-2.0 \
  --processor-file tokenizer.json \
  --processor-file tokenizer_config.json
```

The JSON report contains the detected family/task/modalities, config fingerprint, warnings, adapter selection/rejection reasons and an explicit metadata-only scope. With no adapter registered in the current process, a recognized model is reported as `recognized-but-not-supported`; this is expected and does not imply a broken config. The command never downloads weights, reads tensor payloads, imports to SQLite or runs inference.

## Adapter contract and resolution

Every concrete SIFO adapter declares an `AdapterCapabilities` contract:

- exact architecture classes and, where available, exact `model_type` identifiers;
- model family, supported tasks and modalities;
- accepted source containers (import formats, not inference engines);
- supported tensor dtypes and quantization schemes;
- supported native operators;
- streaming-weight support;
- whether a qualified native Vulkan graph exists, with a CPU reference/hardware-fallback graph only for machines without compatible Vulkan GPUs;
- compatible runtime ABI range.

An adapter implements `validate()` and `build_model_ir()`. Model-specific tensor-name, shape, tied-weight, tokenizer and processor checks belong in that adapter's validation/import contract. The generic factory never invents tensor mappings.

The registry rejects family-only fallback. A matching family is insufficient: the model must match an explicitly declared architecture or adapter ID, model type (when constrained), task, modalities, source format, dtype, quantization, operators and streaming requirements. If two equally specific adapters match, resolution is ambiguous and fails instead of picking one arbitrarily.

Use `registry.explain(descriptor)` or `UniversalModelFactory.explain(inspection)` to obtain a machine-readable report with the status, selected adapter, candidates and per-adapter rejection reasons. Typical states are:

- `unrecognized-architecture`: config cannot be classified reliably;
- `recognized-but-not-supported`: metadata is understood but no registered adapter accepts it;
- `ambiguous`: more than one equally specific adapter matches;
- `adapter-compatible`: one registered adapter accepts the descriptor. This is not an inference claim.

## Native runtime planning

`AdapterRegistry.plan_execution()` accepts fresh `RuntimeCapabilities` supplied by the runtime probe. Each target must declare:

- backend (`vulkan`, or `cpu` only on hardware without a compatible Vulkan GPU);
- runtime ABI version;
- available operators and supported dtypes;
- safe remaining memory budget in bytes;
- whether it can stream weights.

The planner checks adapter qualification, ABI range, operator coverage, dtype declaration, streaming requirements and estimated working-set size. On machines with a compatible physical Vulkan GPU, Vulkan is mandatory and CPU must not be considered as an alternative target. CPU may be selected only when no compatible Vulkan GPU exists; this permits a policy such as Vulkan-first with CPU fallback, but only when each candidate independently passes all checks. It cannot query or configure hardware itself. The runtime must provide fresh post-reservation memory figures, not advertised total VRAM/RAM.

## Example adapter

```python
from sifo.model_factory import AdapterCapabilities, AdapterRegistry

class ExampleDecoderAdapter:
    adapter_id = "example.decoder"
    adapter_version = "1.0.0"
    capabilities = AdapterCapabilities(
        family="decoder-only",
        tasks=("text-generation",),
        modalities=("text",),
        source_formats=("safetensors",),
        model_types=("example_decoder",),
        architectures=("ExampleForCausalLM",),
        operators=("attention", "matmul", "rmsnorm", "rope"),
        supported_dtypes=("bfloat16", "float16"),
        quantizations=("none", "int4"),
        native_cpu=True,
        native_vulkan=False,
    )

    def validate(self, descriptor):
        # Verify every required config and tensor-shape invariant here.
        if descriptor.config.get("hidden_size") != 2048:
            raise ValueError("unsupported hidden_size")

    def build_model_ir(self, descriptor):
        # Return an architecture-specific SIFO graph description.
        return {"graph": "example.decoder/v1"}

registry = AdapterRegistry()
registry.register(ExampleDecoderAdapter())
```

A production adapter must use `ModelCompatibilityError` for expected compatibility failures and must add exact config/tensor fixtures, importer tests, CPU reference parity and Vulkan parity before advertising execution. The example shows the registration contract only; it is not a bundled model implementation.

## SIFO Model IR and provenance

The versioned `sifo.model-ir/v1` envelope carries model identity, family, task, modalities, source format and immutable revision, license, config fingerprint, dtype and quantization metadata, adapter version, runtime ABI, tensor inventory and assets. Tensor names must be unique; declared shapes and SHA-256 hashes are validated.

Importers remain responsible for safe checkpoint parsing, source hash verification, immutable revision pinning, tensor inventory validation and atomic SQLite promotion. The generic factory does not treat file extensions as proof of tensor compatibility.

## Compatibility levels

Keep these levels separate and evidence-based:

- `inspected`: config and available metadata parsed;
- `adapter-compatible`: one registered adapter validates the descriptor;
- `importable`: source tensors/assets are validated and can be imported;
- `storage_verified`: stored tensor inventory and hashes pass verification;
- `cpu_executable`: SIFO-native CPU inference passes reference parity;
- `vulkan_executable`: SIFO-native Vulkan operators/graph pass parity on declared devices;
- `api_ready`: real task inputs produce correct outputs through SIFO APIs;
- `production_qualified`: memory, latency, cancellation, recovery, security and packaging gates pass.

The factory currently provides config inspection, explainable adapter selection, capability checks and runtime planning. It does not automatically create adapters for all recognized families. OLMo3 and Molmo3 remain separate architecture contracts; Molmo3 is not made executable by recognizing its config.

## Safety and implementation rules

- No Ollama, llama.cpp, llama-server, vLLM or SGLang inference delegation. A compatible HTTP protocol may only be a client interface to SIFO-native execution.
- Never use a repository/model name as the sole architecture detector.
- Unknown, custom or composite architectures require a dedicated adapter and explicit config/tensor validation.
- Never accept an adapter based only on broad family similarity.
- Never claim Vulkan execution from a matmul-only kernel or claim memory qualification from a theoretical estimate.
- Keep weights and runtime databases out of Git. Preserve source revisions, licenses and quantization provenance.
- An architecture is supported only to the exact task, modality, dtype, quantization and operator scope covered by its tests.

Universal support is an extensible engineering goal. Each concrete architecture and checkpoint revision must earn its compatibility level through validation and parity evidence.
