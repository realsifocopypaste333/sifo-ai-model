from __future__ import annotations

import pytest

from sifo.model_factory import (
    AdapterCapabilities,
    AdapterRegistry,
    ModelCompatibilityError,
    ModelDescriptor,
    RuntimeCapabilities,
    UniversalModelFactory,
    detect_model_architecture,
    inspect_model_config,
    model_ir_envelope,
)


PIN = "a" * 40


def test_detects_decoder_family_from_model_type_and_architecture_not_repo_name():
    inspection = inspect_model_config(
        "models/anything", 
        {
            "model_type": "llama",
            "architectures": ["LlamaForCausalLM"],
            "hidden_size": 4096,
            "num_hidden_layers": 32,
            "num_attention_heads": 32,
            "vocab_size": 32000,
        },
        source_format="safe-tensors",
        source_revision=PIN,
        license_id="Apache-2.0",
        tensor_dtypes=["BF16"],
        requested_task="text-generation",
    )
    assert inspection.detection.family == "decoder-only"
    assert inspection.detection.modalities == ("text",)
    assert inspection.descriptor.source_format == "safetensors"
    assert inspection.descriptor.tensor_dtypes == ("bfloat16",)
    assert inspection.descriptor.config_sha256
    assert not inspection.warnings


def test_detects_molmo3_as_multimodal_without_claiming_it_is_executable():
    config = {
        "model_type": "molmo3",
        "architectures": ["Molmo3ForConditionalGeneration"],
        "text_config": {
            "hidden_size": 2560,
            "num_hidden_layers": 36,
            "num_attention_heads": 32,
            "vocab_size": 152064,
        },
        "vision_config": {
            "hidden_size": 1152,
            "num_hidden_layers": 25,
            "num_attention_heads": 16,
            "image_size": [378, 378],
            "patch_size": 14,
        },
        "video_config": {"num_frames": 8},
    }
    inspection = inspect_model_config(
        "allenai/Molmo3-4B",
        config,
        source_format="safetensors",
        source_revision=PIN,
        processor_files=["tokenizer_config.json", "processor_config.json"],
    )
    assert inspection.detection.family == "vision-language"
    assert inspection.detection.modalities == ("image", "text", "video")
    assert inspection.detection.task == "image-text-to-text"
    assert inspection.descriptor.family == "vision-language"
    assert inspection.descriptor.config_sha256
    assert "video" in inspection.descriptor.modalities


@pytest.mark.parametrize(
    ("config", "family", "task", "modalities"),
    [
        (
            {"model_type": "bert", "architectures": ["BertForMaskedLM"]},
            "encoder-only", "fill-mask", ("text",),
        ),
        (
            {"model_type": "t5", "architectures": ["T5ForConditionalGeneration"]},
            "encoder-decoder", "sequence-to-sequence", ("text",),
        ),
        (
            {"model_type": "vit", "architectures": ["ViTForImageClassification"]},
            "vision-encoder", "image-classification", ("image",),
        ),
        (
            {"model_type": "wav2vec2", "architectures": ["Wav2Vec2ForCTC"]},
            "audio", "automatic-speech-recognition", ("audio",),
        ),
        (
            {"_class_name": "UNet2DConditionModel"},
            "diffusion", "image-generation", ("image",),
        ),
    ],
)
def test_detects_distinct_model_families(config, family, task, modalities):
    detection = detect_model_architecture(config)
    assert detection.family == family
    assert detection.task == task
    assert detection.modalities == modalities


def test_unknown_architecture_is_reported_instead_of_guessed():
    detection = detect_model_architecture({
        "model_type": "brand_new_private_architecture",
        "architectures": ["BrandNewPrivateModel"],
    })
    assert detection.family == "unknown"
    assert detection.confidence == "low"
    assert detection.task == "unknown"
    assert detection.warnings



def test_detects_omni_models_as_multimodal_with_declared_input_modalities():
    detection = detect_model_architecture({
        "model_type": "qwen2_5_omni",
        "architectures": ["Qwen2_5OmniForConditionalGeneration"],
    })
    assert detection.family == "multimodal"
    assert detection.modalities == ("audio", "image", "text", "video")
    assert detection.task == "multimodal-generation"


def test_inspector_warns_about_untrusted_custom_code_without_executing_it():
    inspection = inspect_model_config(
        "custom/model",
        {
            "model_type": "private_architecture",
            "architectures": ["PrivateForCausalLM"],
            "auto_map": {"AutoModel": "modeling_private.PrivateModel"},
        },
        source_revision=PIN,
    )
    assert inspection.detection.family == "decoder-only"
    assert any("does not execute" in warning for warning in inspection.warnings)
    assert any("license metadata" in warning for warning in inspection.warnings)


def test_config_dimension_validation_rejects_invalid_shapes():
    with pytest.raises(ModelCompatibilityError, match="hidden_size"):
        inspect_model_config(
            "invalid-model",
            {"model_type": "llama", "hidden_size": -1},
        )


def test_inspector_warns_when_source_revision_is_not_immutable():
    inspection = inspect_model_config(
        "example", {"model_type": "llama", "architectures": ["LlamaForCausalLM"]},
        source_revision="main",
    )
    assert any("mutable" in warning for warning in inspection.warnings)


class LlamaCPUAdapter:
    adapter_id = "llama.native"
    adapter_version = "1.2.0"
    capabilities = AdapterCapabilities(
        family="decoder-only",
        tasks=("text-generation",),
        modalities=("text",),
        source_formats=("safetensors", "pytorch"),
        model_types=("llama",),
        architectures=("LlamaForCausalLM",),
        operators=("attention", "matmul", "rmsnorm", "rope"),
        supported_dtypes=("bfloat16", "float16", "float32"),
        quantizations=("none", "int4"),
        native_cpu=True,
        native_vulkan=True,
        supports_streaming_weights=True,
        runtime_abi_min=2,
        runtime_abi_max=3,
    )

    def validate(self, descriptor):
        if descriptor.config.get("hidden_size") not in {4096, 5120}:
            raise ModelCompatibilityError("this adapter build supports only qualified hidden sizes")

    def build_model_ir(self, descriptor):
        return {"graph": "llama.native/v1"}


class FamilyOnlyAdapter:
    adapter_id = "generic.decoder"
    adapter_version = "0.1.0"
    capabilities = AdapterCapabilities(
        family="decoder-only",
        tasks=("text-generation",),
        modalities=("text",),
        source_formats=("safetensors",),
    )

    def validate(self, descriptor):
        return None

    def build_model_ir(self, descriptor):
        return {"graph": "unsafe-family-fallback"}


def _llama_inspection(**overrides):
    options = {
        "model_id": "test-llama",
        "config": {
            "model_type": "llama",
            "architectures": ["LlamaForCausalLM"],
            "hidden_size": 4096,
        },
        "source_format": "safetensors",
        "source_revision": PIN,
        "requested_task": "text-generation",
        "tensor_dtypes": ["BF16"],
        "required_operators": ("attention", "matmul", "rmsnorm", "rope"),
        "estimated_working_set_bytes": 512 * 1024**2,
    }
    options.update(overrides)
    return inspect_model_config(**options)


def test_registry_selects_exact_architecture_adapter():
    registry = AdapterRegistry()
    exact = LlamaCPUAdapter()
    registry.register(exact)
    registry.register(FamilyOnlyAdapter())

    descriptor = _llama_inspection().descriptor
    assert registry.resolve(descriptor) is exact
    report = registry.explain(descriptor)
    assert report["status"] == "adapter-compatible"
    assert report["selected_adapter"] == "llama.native"
    assert "generic.decoder" in report["blockers"]


def test_registry_never_uses_family_only_fallback_for_unregistered_architecture():
    registry = AdapterRegistry()
    registry.register(FamilyOnlyAdapter())
    descriptor = _llama_inspection().descriptor
    with pytest.raises(ModelCompatibilityError, match="no compatible SIFO adapter"):
        registry.resolve(descriptor)


def test_adapter_validation_reports_model_specific_constraint():
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    inspection = _llama_inspection(config={
        "model_type": "llama",
        "architectures": ["LlamaForCausalLM"],
        "hidden_size": 2048,
    })
    with pytest.raises(ModelCompatibilityError, match="qualified hidden sizes"):
        registry.resolve(inspection.descriptor)


def test_runtime_planner_chooses_first_qualified_backend_and_respects_budgets():
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    descriptor = _llama_inspection().descriptor
    plan = registry.plan_execution(
        descriptor,
        [
            RuntimeCapabilities(
                backend="vulkan", runtime_abi=2,
                operators=("matmul", "rmsnorm", "rope"),
                supported_dtypes=("bfloat16",),
                memory_budget_bytes=1024 * 1024**2,
            ),
            RuntimeCapabilities(
                backend="cpu", runtime_abi=2,
                operators=("attention", "matmul", "rmsnorm", "rope"),
                supported_dtypes=("bfloat16",),
                memory_budget_bytes=1024 * 1024**2,
            ),
        ],
    )
    assert plan.backend == "cpu"
    assert plan.adapter_id == "llama.native"


def test_runtime_planner_rejects_incompatible_abi_and_memory_instead_of_guessing():
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    descriptor = _llama_inspection().descriptor
    with pytest.raises(ModelCompatibilityError, match="no supplied native runtime"):
        registry.plan_execution(
            descriptor,
            [
                RuntimeCapabilities(
                    backend="cpu", runtime_abi=9,
                    operators=("attention", "matmul", "rmsnorm", "rope"),
                    supported_dtypes=("bfloat16",),
                    memory_budget_bytes=1,
                )
            ],
        )


def test_runtime_planner_requires_explicit_dtype_capability_declaration():
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    with pytest.raises(ModelCompatibilityError, match="did not declare supported tensor dtypes"):
        registry.plan_execution(
            _llama_inspection().descriptor,
            [RuntimeCapabilities(
                backend="cpu", runtime_abi=2,
                operators=("attention", "matmul", "rmsnorm", "rope"),
                memory_budget_bytes=1024 * 1024**2,
            )],
        )


def test_universal_factory_explains_inspection_and_missing_adapter():
    factory = UniversalModelFactory()
    inspection = factory.inspect(
        "unknown-local-model",
        {"model_type": "llama", "architectures": ["LlamaForCausalLM"]},
        source_format="safetensors",
        source_revision=PIN,
    )
    report = factory.explain(inspection)
    assert report["status"] == "recognized-but-not-supported"
    assert report["selected_adapter"] is None
    assert report["native_execution_claim"] is False


def test_model_ir_preserves_provenance_and_validates_tensor_names():
    descriptor = ModelDescriptor(
        model_id="x", architecture="example.decoder", model_type="example",
        task="text-generation", modalities=("text",), source_format="safetensors",
        source_revision=PIN, license_id="Apache-2.0",
    )
    ir = model_ir_envelope(
        descriptor,
        adapter_id="example.decoder",
        adapter_version="1.0.0",
        runtime_abi="1",
        tensor_manifest=[{"name": "w", "shape": [2, 2], "sha256": "0" * 64}],
    )
    assert ir["schema"] == "sifo.model-ir/v1"
    assert ir["model"]["source_revision"] == PIN
    assert ir["tensors"][0]["name"] == "w"
    with pytest.raises(ModelCompatibilityError, match="duplicate tensor"):
        model_ir_envelope(
            descriptor,
            adapter_id="example.decoder",
            adapter_version="1.0.0",
            runtime_abi="1",
            tensor_manifest=[{"name": "w"}, {"name": "w"}],
        )


def test_source_format_and_capability_tags_are_normalized():
    descriptor = ModelDescriptor(
        model_id="x", architecture="x", model_type="x", task="text-generation",
        modalities=("Text",), source_format="safe-tensors",
    )
    assert descriptor.modalities == ("text",)
    assert descriptor.source_format == "safetensors"


def test_runtime_planner_refuses_an_unmeasured_working_set():
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    inspection = _llama_inspection(estimated_working_set_bytes=0)
    runtime = RuntimeCapabilities(
        backend="cpu",
        runtime_abi=2,
        operators=("attention", "matmul", "rmsnorm", "rope"),
        supported_dtypes=("bfloat16",),
        memory_budget_bytes=1024 * 1024**2,
    )
    with pytest.raises(ModelCompatibilityError, match="working-set estimate is missing"):
        registry.plan_execution(inspection.descriptor, [runtime])


def test_runtime_capability_refuses_unknown_or_zero_memory_budget():
    with pytest.raises(ModelCompatibilityError, match="measured positive byte count"):
        RuntimeCapabilities(backend="cpu", runtime_abi=1, memory_budget_bytes=0)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"tensor_dtypes": []}, "tensor dtype inventory is missing"),
        ({"required_operators": []}, "required operator inventory is missing"),
    ],
)
def test_runtime_planner_requires_tensor_and_operator_evidence(overrides, message):
    registry = AdapterRegistry()
    registry.register(LlamaCPUAdapter())
    inspection = _llama_inspection(**overrides)
    runtime = RuntimeCapabilities(
        backend="cpu",
        runtime_abi=2,
        operators=("attention", "matmul", "rmsnorm", "rope"),
        supported_dtypes=("bfloat16",),
        memory_budget_bytes=1024 * 1024**2,
    )
    with pytest.raises(ModelCompatibilityError, match=message):
        registry.plan_execution(inspection.descriptor, [runtime])
