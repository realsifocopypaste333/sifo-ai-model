"""Universal, fail-closed model inspection and native adapter selection.

This module recognizes model metadata and negotiates explicitly registered SIFO
adapters. Recognition is not an execution claim: a model is executable only
when a concrete adapter and a compatible native runtime are both available.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any, Protocol


class ModelCompatibilityError(ValueError):
    """A model cannot be mapped safely to a registered SIFO-native adapter."""


def _tag(value: str, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelCompatibilityError(f"{field_name} must be a non-empty string")
    return value.strip().lower().replace(" ", "_")


def _string_values(values: Sequence[str], *, field_name: str) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ModelCompatibilityError(f"{field_name} must be a sequence of strings")
    if any(not isinstance(item, str) or not item.strip() for item in values):
        raise ModelCompatibilityError(f"{field_name} must contain only non-empty strings")
    return tuple(values)


def _tags(values: Sequence[str], *, field_name: str) -> tuple[str, ...]:
    values = _string_values(values, field_name=field_name)
    return tuple(sorted({_tag(item, field_name=field_name) for item in values}))


def _dtype_tag(value: str) -> str:
    key = _tag(value, field_name="dtype").replace("-", "").replace("_", "")
    aliases = {
        "f16": "float16", "fp16": "float16", "float16": "float16", "half": "float16",
        "bf16": "bfloat16", "bfloat16": "bfloat16",
        "f32": "float32", "fp32": "float32", "float32": "float32",
        "f64": "float64", "fp64": "float64", "float64": "float64",
        "i8": "int8", "int8": "int8", "u8": "uint8", "uint8": "uint8",
        "i16": "int16", "int16": "int16", "i32": "int32", "int32": "int32",
        "i64": "int64", "int64": "int64",
        "f8e4m3": "float8_e4m3", "f8e5m2": "float8_e5m2",
    }
    return aliases.get(key, key)


def _source_format_tag(value: str) -> str:
    key = _tag(value, field_name="source_format").replace("-", "_")
    aliases = {
        "safetensor": "safetensors", "safe_tensors": "safetensors",
        "pt": "pytorch_state_dict", "pth": "pytorch_state_dict",
        "bin": "pytorch_state_dict", "pytorch": "pytorch_state_dict",
        "onnxruntime": "onnx", "ggml": "gguf",
    }
    return aliases.get(key, key)


# These are config.model_type identifiers, not marketing-name guesses.
# The sets are intentionally conservative and can be extended by tests.
_DECODER_TYPES = frozenset({
    "apertus", "bloom", "chatglm", "cohere", "command_r", "dbrx",
    "deepseek_v2", "deepseek_v3", "falcon", "gemma", "gemma2",
    "gemma3_text", "gpt2", "gpt_bigcode", "gpt_neox", "granite",
    "internlm2", "llama", "mamba", "mamba2", "minicpm", "mistral",
    "mixtral", "mpt", "olmo", "olmo2", "olmo3", "phi", "phi3",
    "qwen", "qwen2", "qwen2_moe", "qwen3", "qwen3_moe",
    "stablelm", "starcoder2", "xglm", "xlnet", "yi",
})
_ENCODER_TYPES = frozenset({
    "albert", "bert", "camembert", "deberta", "deberta_v2",
    "distilbert", "electra", "ernie", "jina_bert", "mpnet",
    "modernbert", "mobilebert", "nomic_bert", "roberta",
    "sentence_transformer", "xlm_roberta",
})
_SEQ2SEQ_TYPES = frozenset({
    "bart", "blenderbot", "flan_t5", "longt5", "m2m_100",
    "marian", "mbart", "mt5", "pegasus", "prophetnet", "t5",
})
_VISION_TYPES = frozenset({
    "beit", "convnext", "deit", "dinov2", "eva", "mobilenet_v2",
    "resnet", "sam", "swin", "vit",
})
_DUAL_ENCODER_TYPES = frozenset({
    "align", "altclip", "chinese_clip", "clip", "siglip", "siglip2",
})
_AUDIO_TYPES = frozenset({
    "audio_spectrogram_transformer", "bark", "dac", "encodec",
    "hubert", "mimi", "musicgen", "parler_tts", "sew",
    "speecht5", "unispeech", "unispeech_sat", "vits", "wav2vec2",
    "wavlm", "whisper",
})
_AUDIO_TEXT_TYPES = frozenset({"qwen2_audio", "seamless_m4t"})
_OMNI_TYPES = frozenset({"qwen2_5_omni"})
_VIDEO_TYPES = frozenset({"llama4", "qwen2_5_vl", "qwen3_vl", "qwen2_5_omni"})
_VISION_LANGUAGE_TYPES = frozenset({
    "aria", "florence2", "fuyu", "gemma3", "idefics", "idefics2",
    "internvl_chat", "llava", "llava_next", "llava_onevision",
    "llama4", "molmo", "molmo3", "paligemma", "pixtral",
    "qwen2_vl", "qwen2_5_vl", "qwen3_vl", "video_llava",
    "qwen2_5_omni",
})
_DIFFUSION_ARCHITECTURES = frozenset({
    "AutoencoderKL", "ControlNetModel", "PriorTransformer",
    "UNet2DConditionModel", "UNet2DModel", "UNet3DConditionModel",
    "Transformer2DModel", "VQModel",
})
_DIMENSION_KEYS = (
    "hidden_size", "intermediate_size", "num_hidden_layers",
    "num_attention_heads", "num_key_value_heads", "head_dim",
    "vocab_size", "max_position_embeddings", "image_size",
    "patch_size", "num_channels",
)
_IMMUTABLE_REVISION = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)


@dataclass(frozen=True)
class ModelDescriptor:
    """Validated, source-independent description passed to architecture adapters."""

    model_id: str
    architecture: str
    model_type: str
    task: str
    modalities: tuple[str, ...]
    source_format: str
    config: Mapping[str, Any] = field(default_factory=dict)
    source_revision: str | None = None
    license_id: str | None = None
    family: str = "unknown"
    tensor_dtypes: tuple[str, ...] = ()
    quantization: str = "none"
    required_operators: tuple[str, ...] = ()
    estimated_working_set_bytes: int = 0
    requires_streaming_weights: bool = False
    config_sha256: str | None = None

    def __post_init__(self) -> None:
        for name in ("model_id", "architecture", "model_type", "task"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ModelCompatibilityError(f"{name} must be a non-empty string")
        if not isinstance(self.config, Mapping):
            raise ModelCompatibilityError("config must be a mapping")
        object.__setattr__(self, "model_id", self.model_id.strip())
        object.__setattr__(self, "architecture", self.architecture.strip())
        object.__setattr__(self, "model_type", self.model_type.strip().lower().replace("-", "_"))
        object.__setattr__(self, "task", _tag(self.task, field_name="task"))
        object.__setattr__(self, "family", _tag(self.family, field_name="family"))
        object.__setattr__(self, "modalities", _tags(self.modalities, field_name="modality"))
        object.__setattr__(self, "source_format", _source_format_tag(self.source_format))
        dtype_values = _string_values(self.tensor_dtypes, field_name="tensor_dtypes")
        object.__setattr__(self, "tensor_dtypes", tuple(sorted({
            _dtype_tag(item) for item in dtype_values
        })))
        object.__setattr__(
            self, "quantization", _tag(self.quantization, field_name="quantization")
        )
        object.__setattr__(
            self, "required_operators",
            _tags(self.required_operators, field_name="operator"),
        )
        if isinstance(self.estimated_working_set_bytes, bool) or not isinstance(self.estimated_working_set_bytes, int) or self.estimated_working_set_bytes < 0:
            raise ModelCompatibilityError("estimated_working_set_bytes cannot be negative")
        if self.source_revision is not None and (
            not isinstance(self.source_revision, str) or not self.source_revision.strip()
        ):
            raise ModelCompatibilityError("source_revision must be a non-empty string when supplied")
        if not isinstance(self.requires_streaming_weights, bool):
            raise ModelCompatibilityError("requires_streaming_weights must be a boolean")


@dataclass(frozen=True)
class AdapterCapabilities:
    """Exact compatibility contract declared by one SIFO-owned adapter."""

    family: str
    tasks: tuple[str, ...]
    modalities: tuple[str, ...]
    source_formats: tuple[str, ...]
    model_types: tuple[str, ...] = ()
    architectures: tuple[str, ...] = ()
    operators: tuple[str, ...] = ()
    supported_dtypes: tuple[str, ...] = ()
    quantizations: tuple[str, ...] = ("none",)
    native_cpu: bool = False
    native_vulkan: bool = False
    supports_streaming_weights: bool = True
    runtime_abi_min: int = 1
    runtime_abi_max: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "family", _tag(self.family, field_name="family"))
        for field_name in (
            "tasks", "modalities", "source_formats", "model_types",
            "architectures", "operators", "quantizations",
        ):
            values = _string_values(getattr(self, field_name), field_name=field_name)
            if field_name == "source_formats":
                normalized = tuple(sorted({_source_format_tag(item) for item in values}))
            elif field_name == "model_types":
                normalized = tuple(sorted({item.strip().lower().replace("-", "_") for item in values}))
            elif field_name == "architectures":
                normalized = tuple(sorted({item.strip().lower() for item in values if item.strip()}))
            else:
                normalized = _tags(values, field_name=field_name[:-1] or field_name) if values else ()
            object.__setattr__(self, field_name, normalized)
        dtype_values = _string_values(self.supported_dtypes, field_name="supported_dtypes")
        object.__setattr__(self, "supported_dtypes", tuple(sorted({
            _dtype_tag(item) for item in dtype_values
        })))
        if not self.tasks or not self.modalities or not self.source_formats:
            raise ModelCompatibilityError(
                "adapter must declare at least one task, modality and source format"
            )
        if not self.quantizations:
            raise ModelCompatibilityError("adapter quantizations cannot be empty")
        for name in ("native_cpu", "native_vulkan", "supports_streaming_weights"):
            if not isinstance(getattr(self, name), bool):
                raise ModelCompatibilityError(f"{name} must be a boolean")
        if (
            isinstance(self.runtime_abi_min, bool) or not isinstance(self.runtime_abi_min, int)
            or self.runtime_abi_min < 1
        ):
            raise ModelCompatibilityError("runtime_abi_min must be a positive integer")
        if self.runtime_abi_max is not None and (
            isinstance(self.runtime_abi_max, bool) or not isinstance(self.runtime_abi_max, int)
            or self.runtime_abi_max < self.runtime_abi_min
        ):
            raise ModelCompatibilityError("runtime_abi_max must be an integer no lower than runtime_abi_min")


class ArchitectureAdapter(Protocol):
    adapter_id: str
    adapter_version: str
    capabilities: AdapterCapabilities

    def validate(self, descriptor: ModelDescriptor) -> None: ...

    def build_model_ir(self, descriptor: ModelDescriptor) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ArchitectureDetection:
    model_type: str
    architectures: tuple[str, ...]
    family: str
    modalities: tuple[str, ...]
    task: str
    confidence: str
    evidence: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class ModelInspection:
    descriptor: ModelDescriptor
    detection: ArchitectureDetection
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class RuntimeCapabilities:
    """Fresh runtime facts; memory_budget_bytes must be the remaining safe budget."""

    backend: str
    runtime_abi: int
    operators: tuple[str, ...] = ()
    supported_dtypes: tuple[str, ...] = ()
    memory_budget_bytes: int = 0
    supports_streaming_weights: bool = True

    def __post_init__(self) -> None:
        backend = _tag(self.backend, field_name="backend")
        if backend not in {"cpu", "vulkan"}:
            raise ModelCompatibilityError("native backend must be 'cpu' or 'vulkan'")
        object.__setattr__(self, "backend", backend)
        object.__setattr__(self, "operators", _tags(self.operators, field_name="operator"))
        dtype_values = _string_values(self.supported_dtypes, field_name="supported_dtypes")
        object.__setattr__(self, "supported_dtypes", tuple(sorted({
            _dtype_tag(item) for item in dtype_values
        })))
        if (
            isinstance(self.runtime_abi, bool) or not isinstance(self.runtime_abi, int)
            or self.runtime_abi < 1 or isinstance(self.memory_budget_bytes, bool)
            or not isinstance(self.memory_budget_bytes, int) or self.memory_budget_bytes < 1
        ):
            raise ModelCompatibilityError(
                "runtime ABI must be positive and memory budget must be a measured positive byte count"
            )


@dataclass(frozen=True)
class ExecutionPlan:
    adapter_id: str
    adapter_version: str
    backend: str
    runtime_abi: int
    estimated_working_set_bytes: int
    reason: str


def _architecture_task(architectures: tuple[str, ...], family: str, model_type: str) -> str:
    if model_type in _OMNI_TYPES:
        return "multimodal-generation"
    if model_type in _AUDIO_TEXT_TYPES:
        return "audio-text-to-text"
    task_suffixes = (
        ("ForImageTextToText", "image-text-to-text"),
        ("ForVideoClassification", "video-classification"),
        ("ForDepthEstimation", "depth-estimation"),
        ("ForObjectDetection", "object-detection"),
        ("ForUniversalSegmentation", "image-segmentation"),
        ("ForInstanceSegmentation", "image-segmentation"),
        ("ForImageSegmentation", "image-segmentation"),
        ("ForSemanticSegmentation", "image-segmentation"),
        ("ForImageClassification", "image-classification"),
        ("ForAudioClassification", "audio-classification"),
        ("ForTokenClassification", "token-classification"),
        ("ForSequenceClassification", "sequence-classification"),
        ("ForQuestionAnswering", "question-answering"),
        ("ForMaskedLM", "fill-mask"),
        ("ForSeq2SeqLM", "sequence-to-sequence"),
        ("ForSpeechSeq2Seq", "automatic-speech-recognition"),
        ("ForCTC", "automatic-speech-recognition"),
        ("ForCausalLM", "text-generation"),
        ("ForConditionalGeneration", "image-text-to-text" if family == "vision-language"
         else "automatic-speech-recognition" if model_type == "whisper"
         else "sequence-to-sequence"),
    )
    for architecture in architectures:
        for suffix, task in task_suffixes:
            if architecture.endswith(suffix):
                return task
    defaults = {
        "decoder-only": "text-generation",
        "encoder-decoder": "sequence-to-sequence",
        "vision-language": "image-text-to-text",
        "audio-language": "audio-text-to-text",
        "diffusion": "image-generation",
        "dual-encoder": "cross-modal-embedding",
    }
    return defaults.get(family, "unknown")


def detect_model_architecture(config: Mapping[str, Any]) -> ArchitectureDetection:
    """Detect a Transformers-style architecture from config fields, never repo names."""
    if not isinstance(config, Mapping):
        raise ModelCompatibilityError("model config must be a JSON object")

    raw_type = config.get("model_type", "")
    if raw_type is not None and not isinstance(raw_type, str):
        raise ModelCompatibilityError("config.model_type must be a string")
    model_type = str(raw_type or "").strip().lower().replace("-", "_")
    raw_architectures = config.get("architectures", ())
    if raw_architectures is None:
        raw_architectures = ()
    if not isinstance(raw_architectures, Sequence) or isinstance(raw_architectures, (str, bytes)):
        raise ModelCompatibilityError("config.architectures must be a list of class names")
    architectures = tuple(
        item.strip() for item in raw_architectures
        if isinstance(item, str) and item.strip()
    )
    if len(architectures) != len(raw_architectures):
        raise ModelCompatibilityError("config.architectures contains a non-string or blank entry")

    evidence: list[str] = []
    warnings: list[str] = []
    family = "unknown"
    if model_type in _OMNI_TYPES:
        family = "multimodal"
        evidence.append(f"known omni model_type={model_type}")
    elif model_type in _VISION_LANGUAGE_TYPES:
        family = "vision-language"
        evidence.append(f"known multimodal model_type={model_type}")
    elif model_type in _AUDIO_TEXT_TYPES:
        family = "audio-language"
        evidence.append(f"known audio-language model_type={model_type}")
    elif model_type in _DUAL_ENCODER_TYPES:
        family = "dual-encoder"
        evidence.append(f"known dual-encoder model_type={model_type}")
    elif model_type in _DECODER_TYPES:
        family = "decoder-only"
        evidence.append(f"known decoder model_type={model_type}")
    elif model_type in _ENCODER_TYPES:
        family = "encoder-only"
        evidence.append(f"known encoder model_type={model_type}")
    elif model_type in _SEQ2SEQ_TYPES:
        family = "encoder-decoder"
        evidence.append(f"known encoder-decoder model_type={model_type}")
    elif model_type in _VISION_TYPES:
        family = "vision-encoder"
        evidence.append(f"known vision model_type={model_type}")
    elif model_type in _AUDIO_TYPES:
        family = "audio"
        evidence.append(f"known audio model_type={model_type}")

    diffusion_name = str(config.get("_class_name", "") or "")
    if family == "unknown" and (
        diffusion_name in _DIFFUSION_ARCHITECTURES
        or any(name in _DIFFUSION_ARCHITECTURES for name in architectures)
    ):
        family = "diffusion"
        evidence.append("recognized Diffusers component class")
    if family == "unknown":
        if any(name.endswith("ForCausalLM") for name in architectures):
            family = "decoder-only"
            evidence.append("architecture class ends with ForCausalLM")
        elif any(name.endswith("ForSeq2SeqLM") for name in architectures):
            family = "encoder-decoder"
            evidence.append("architecture class ends with ForSeq2SeqLM")
        elif any(name.endswith("ForMaskedLM") for name in architectures):
            family = "encoder-only"
            evidence.append("architecture class ends with ForMaskedLM")
        elif any(name.endswith("ForImageClassification") for name in architectures):
            family = "vision-encoder"
            evidence.append("architecture class ends with ForImageClassification")
        elif any(name.endswith("ForCTC") for name in architectures):
            family = "audio"
            evidence.append("architecture class ends with ForCTC")
        elif any("VisionEncoderDecoder" in name or "ImageTextToText" in name
                 for name in architectures):
            family = "vision-language"
            evidence.append("architecture class declares a vision/text composite")

    subconfigs = {
        key: config.get(key) for key in (
            "text_config", "vision_config", "image_config", "audio_config", "video_config"
        )
        if isinstance(config.get(key), Mapping)
    }
    has_vision = "vision_config" in subconfigs or "image_config" in subconfigs
    has_audio = "audio_config" in subconfigs
    has_video = "video_config" in subconfigs or model_type in _VIDEO_TYPES
    if family == "decoder-only" and has_vision:
        family = "vision-language"
        evidence.append("decoder config contains a dedicated vision subconfig")
    if has_vision and has_audio:
        family = "multimodal"
        evidence.append("config declares both vision and audio subconfigs")
    elif family == "unknown" and (has_vision or has_audio):
        family = "multimodal"
        evidence.append("config declares modality-specific subconfigs")
    if family == "unknown":
        warnings.append("model_type and architecture class are not in the built-in recognition catalog")

    modalities_by_family = {
        "decoder-only": {"text"},
        "encoder-only": {"text"},
        "encoder-decoder": {"text"},
        "vision-encoder": {"image"},
        "dual-encoder": {"image", "text"},
        "vision-language": {"image", "text"},
        "audio": {"audio"},
        "audio-language": {"audio", "text"},
        "diffusion": {"image"},
        "multimodal": set(),
        "unknown": set(),
    }
    modalities = set(modalities_by_family[family])
    if model_type in _OMNI_TYPES:
        modalities.update({"text", "image", "audio", "video"})
    if "text_config" in subconfigs:
        modalities.add("text")
    if has_vision:
        modalities.add("image")
    if has_audio:
        modalities.add("audio")
    if has_video:
        modalities.add("video")
    if family == "multimodal" and not modalities:
        warnings.append("composite architecture has no positively identified input modality")

    task = _architecture_task(architectures, family, model_type)
    if task == "unknown" and family == "encoder-only":
        if any(name.endswith("ForSequenceClassification") for name in architectures):
            task = "sequence-classification"
        elif any(name.endswith("ForTokenClassification") for name in architectures):
            task = "token-classification"
    confidence = "high" if model_type in (
        _DECODER_TYPES | _ENCODER_TYPES | _SEQ2SEQ_TYPES | _VISION_TYPES
        | _DUAL_ENCODER_TYPES | _AUDIO_TYPES | _AUDIO_TEXT_TYPES | _VISION_LANGUAGE_TYPES
    ) else "medium" if family != "unknown" else "low"
    if not model_type:
        warnings.append("config.model_type is missing; architecture-class detection is less reliable")
    if len(architectures) > 1:
        warnings.append("multiple architecture classes are declared; a task-specific adapter must disambiguate")
    return ArchitectureDetection(
        model_type=model_type,
        architectures=architectures,
        family=family,
        modalities=tuple(sorted(modalities)),
        task=task,
        confidence=confidence,
        evidence=tuple(evidence),
        warnings=tuple(warnings),
    )


def _validate_config_dimensions(config: Mapping[str, Any], prefix: str = "config") -> None:
    vector_keys = {"image_size", "patch_size"}
    for key in _DIMENSION_KEYS:
        value = config.get(key)
        if value is None:
            continue
        if key in vector_keys and isinstance(value, (list, tuple)):
            valid = bool(value) and all(
                isinstance(item, int) and not isinstance(item, bool) and item > 0
                for item in value
            )
        else:
            valid = isinstance(value, int) and not isinstance(value, bool) and value > 0
        if not valid:
            expected = "positive integer(s)" if key in vector_keys else "a positive integer"
            raise ModelCompatibilityError(f"{prefix}.{key} must contain {expected}")
    for key in (
        "text_config", "vision_config", "image_config", "audio_config", "video_config",
        "encoder", "decoder",
    ):
        nested = config.get(key)
        if isinstance(nested, Mapping):
            _validate_config_dimensions(nested, f"{prefix}.{key}")


def inspect_model_config(
    model_id: str,
    config: Mapping[str, Any],
    *,
    source_format: str = "unknown",
    source_revision: str | None = None,
    license_id: str | None = None,
    requested_task: str | None = None,
    tensor_dtypes: Sequence[str] = (),
    tensor_names: Sequence[str] = (),
    processor_files: Sequence[str] | None = None,
    estimated_working_set_bytes: int = 0,
    requested_architecture: str | None = None,
    requested_family: str | None = None,
    requested_modalities: Sequence[str] | None = None,
    quantization: str = "none",
    required_operators: Sequence[str] = (),
    requires_streaming_weights: bool = False,
) -> ModelInspection:
    """Build a deterministic model descriptor from config and optional file inventory."""
    if not isinstance(config, Mapping):
        raise ModelCompatibilityError("model config must be a JSON object")
    for name, value in (
        ("tensor_dtypes", tensor_dtypes),
        ("tensor_names", tensor_names),
        ("required_operators", required_operators),
    ):
        _string_values(value, field_name=name)
    if requested_modalities is not None:
        _string_values(requested_modalities, field_name="requested_modalities")
    if processor_files is not None:
        _string_values(processor_files, field_name="processor_files")
    _validate_config_dimensions(config)
    detection = detect_model_architecture(config)
    architecture = requested_architecture or (
        detection.architectures[0] if detection.architectures
        else detection.model_type or "unknown"
    )
    family = requested_family or detection.family
    modalities = tuple(requested_modalities) if requested_modalities is not None else (
        detection.modalities or ("unknown",)
    )
    try:
        canonical_config = json.dumps(
            config, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ModelCompatibilityError(f"config is not canonical JSON data: {exc}") from exc
    config_sha256 = hashlib.sha256(canonical_config).hexdigest()
    task = _tag(requested_task, field_name="requested_task") if requested_task else detection.task
    descriptor = ModelDescriptor(
        model_id=model_id,
        architecture=architecture,
        model_type=detection.model_type or "unknown",
        task=task,
        modalities=modalities,
        source_format=source_format,
        config=config,
        source_revision=source_revision,
        license_id=license_id,
        family=family,
        tensor_dtypes=tuple(tensor_dtypes),
        quantization=quantization,
        required_operators=tuple(required_operators),
        estimated_working_set_bytes=estimated_working_set_bytes,
        requires_streaming_weights=requires_streaming_weights,
        config_sha256=config_sha256,
    )
    warnings = list(detection.warnings)
    if source_revision is None:
        warnings.append("source revision is not pinned; import must resolve an immutable revision")
    elif not _IMMUTABLE_REVISION.fullmatch(source_revision):
        warnings.append("source revision is mutable or not a 40-character commit SHA")
    if config.get("auto_map") or config.get("trust_remote_code"):
        warnings.append(
            "custom/remote model code is declared; SIFO inspection does not execute it"
        )
    if license_id is None:
        warnings.append("license metadata was not supplied; review the upstream license before import")
    if processor_files is not None:
        processor_files = _string_values(processor_files, field_name="processor_files")
        file_names = {_asset_basename(name) for name in processor_files}
        text_files = {"tokenizer.json", "tokenizer_config.json", "vocab.json", "spiece.model"}
        modality_files = {
            "image": {"preprocessor_config.json", "processor_config.json"},
            "audio": {"preprocessor_config.json", "processor_config.json"},
            "video": {"preprocessor_config.json", "processor_config.json"},
        }
        if "text" in descriptor.modalities and not file_names.intersection(text_files):
            warnings.append("text model has no recognized tokenizer asset in the inspected file list")
        for modality, candidates in modality_files.items():
            if modality in descriptor.modalities and not file_names.intersection(candidates):
                warnings.append(f"{modality} modality has no recognized processor config in the inspected file list")
    if isinstance(tensor_names, (str, bytes)):
        raise ModelCompatibilityError("tensor_names must be a sequence of complete tensor names")
    if tensor_names and len(set(tensor_names)) != len(tensor_names):
        raise ModelCompatibilityError("tensor inventory contains duplicate tensor names")
    if requested_family:
        warnings.append("architecture family was explicitly supplied by the caller")
    if requested_modalities is not None:
        warnings.append("input/output modalities were explicitly supplied by the caller")
    if requested_architecture:
        warnings.append("architecture class was explicitly supplied by the caller")
    if requested_task and task != detection.task:
        warnings.append("task differs from the task inferred from the architecture")
    return ModelInspection(descriptor, detection, tuple(dict.fromkeys(warnings)))


def _asset_basename(value: str) -> str:
    """Normalize a repo-relative filename without accepting path traversal."""
    if not isinstance(value, str) or not value or "\\" in value:
        raise ModelCompatibilityError("asset names must be non-empty POSIX-relative paths")
    parts = value.split("/")
    if value.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise ModelCompatibilityError(f"unsafe asset path: {value!r}")
    return parts[-1]


class AdapterRegistry:
    """Explicit native adapter registry with explainable, fail-closed matching."""

    def __init__(self) -> None:
        self._adapters: dict[str, ArchitectureAdapter] = {}

    def register(self, adapter: ArchitectureAdapter) -> None:
        adapter_id = getattr(adapter, "adapter_id", None)
        capabilities = getattr(adapter, "capabilities", None)
        if not isinstance(adapter_id, str) or not adapter_id.strip():
            raise ModelCompatibilityError("adapter must declare a non-empty adapter_id")
        if not isinstance(capabilities, AdapterCapabilities):
            raise ModelCompatibilityError("adapter must declare AdapterCapabilities")
        key = adapter_id.strip().lower()
        if key in self._adapters:
            raise ModelCompatibilityError(f"invalid or duplicate adapter id: {key!r}")
        version = getattr(adapter, "adapter_version", None)
        if not isinstance(version, str) or not version.strip():
            raise ModelCompatibilityError("adapter must declare a non-empty adapter_version")
        if not callable(getattr(adapter, "validate", None)) or not callable(
            getattr(adapter, "build_model_ir", None)
        ):
            raise ModelCompatibilityError("adapter must implement validate() and build_model_ir()")
        self._adapters[key] = adapter

    def get(self, adapter_id: str) -> ArchitectureAdapter:
        try:
            return self._adapters[adapter_id.strip().lower()]
        except KeyError as exc:
            raise ModelCompatibilityError(
                f"no SIFO-native adapter is registered for {adapter_id!r}; "
                "external inference fallback is disabled"
            ) from exc

    @staticmethod
    def _blockers(adapter: ArchitectureAdapter, descriptor: ModelDescriptor) -> list[str]:
        caps = adapter.capabilities
        blockers: list[str] = []
        architecture = descriptor.architecture.lower()
        if caps.architectures:
            if architecture not in caps.architectures:
                blockers.append(f"architecture '{descriptor.architecture}' is not declared")
        elif adapter.adapter_id.strip().lower() != architecture:
            blockers.append("adapter does not explicitly declare this architecture")
        if caps.model_types and descriptor.model_type not in caps.model_types:
            blockers.append(f"model_type '{descriptor.model_type}' is not declared")
        if descriptor.family != "unknown" and caps.family != descriptor.family:
            blockers.append(f"family mismatch: model={descriptor.family}, adapter={caps.family}")
        if descriptor.task not in caps.tasks:
            blockers.append(f"task '{descriptor.task}' is not supported")
        missing_modalities = sorted(set(descriptor.modalities) - set(caps.modalities))
        if missing_modalities:
            blockers.append("unsupported modalities: " + ", ".join(missing_modalities))
        if descriptor.source_format not in caps.source_formats:
            blockers.append(f"source format '{descriptor.source_format}' is not supported")
        if descriptor.tensor_dtypes and not caps.supported_dtypes:
            blockers.append("adapter does not declare supported tensor dtypes")
        elif caps.supported_dtypes:
            missing_dtypes = sorted(set(descriptor.tensor_dtypes) - set(caps.supported_dtypes))
            if missing_dtypes:
                blockers.append("unsupported tensor dtypes: " + ", ".join(missing_dtypes))
        if descriptor.quantization not in caps.quantizations:
            blockers.append(f"quantization '{descriptor.quantization}' is not supported")
        missing_ops = sorted(set(descriptor.required_operators) - set(caps.operators))
        if missing_ops:
            blockers.append("adapter lacks operators: " + ", ".join(missing_ops))
        if descriptor.requires_streaming_weights and not caps.supports_streaming_weights:
            blockers.append("adapter does not support streaming weights")
        return blockers

    @staticmethod
    def _specificity(adapter: ArchitectureAdapter) -> tuple[int, int, int, int]:
        caps = adapter.capabilities
        return (
            int(bool(caps.architectures)),
            int(bool(caps.model_types)),
            int(bool(caps.operators)),
            int(bool(caps.supported_dtypes)),
        )

    def explain(self, descriptor: ModelDescriptor) -> dict[str, Any]:
        """Return selection candidates and precise rejection reasons without raising."""
        blockers: dict[str, list[str]] = {}
        viable: list[ArchitectureAdapter] = []
        for adapter_id, adapter in sorted(self._adapters.items()):
            reasons = self._blockers(adapter, descriptor)
            if not reasons:
                try:
                    adapter.validate(descriptor)
                except ModelCompatibilityError as exc:
                    reasons.append(str(exc))
            if reasons:
                blockers[adapter_id] = reasons
            else:
                viable.append(adapter)
        selected = None
        ambiguous: list[str] = []
        if viable:
            ranked = sorted(
                viable,
                key=lambda item: (self._specificity(item), item.adapter_id),
                reverse=True,
            )
            best_score = self._specificity(ranked[0])
            best = [item for item in ranked if self._specificity(item) == best_score]
            if len(best) == 1:
                selected = best[0]
            else:
                ambiguous = sorted(item.adapter_id for item in best)
        family = descriptor.family
        if selected:
            status = "adapter-compatible"
        elif ambiguous:
            status = "ambiguous"
        elif family == "unknown":
            status = "unrecognized-architecture"
        else:
            status = "recognized-but-not-supported"
        return {
            "model_id": descriptor.model_id,
            "architecture": descriptor.architecture,
            "model_type": descriptor.model_type,
            "family": family,
            "task": descriptor.task,
            "modalities": list(descriptor.modalities),
            "source_format": descriptor.source_format,
            "status": status,
            "selected_adapter": selected.adapter_id if selected else None,
            "candidate_adapters": sorted(item.adapter_id for item in viable),
            "ambiguous_adapters": ambiguous,
            "blockers": blockers,
            "registered_adapter_count": len(self._adapters),
            "native_execution_claim": False,
        }

    def resolve(self, descriptor: ModelDescriptor) -> ArchitectureAdapter:
        report = self.explain(descriptor)
        selected = report["selected_adapter"]
        if selected:
            return self.get(selected)
        if report["status"] == "ambiguous":
            raise ModelCompatibilityError(
                "model adapter resolution is ambiguous: "
                + ", ".join(report["ambiguous_adapters"])
            )
        details = "; ".join(
            f"{adapter}: {', '.join(reasons)}"
            for adapter, reasons in report["blockers"].items()
        )
        raise ModelCompatibilityError(
            f"no compatible SIFO adapter for {descriptor.architecture!r} "
            f"(family={descriptor.family}, task={descriptor.task}); "
            f"registered={report['registered_adapter_count']}"
            + (f"; rejections: {details}" if details else "")
            + "; external inference fallback is disabled"
        )

    def plan_execution(
        self,
        descriptor: ModelDescriptor,
        runtime_targets: Sequence[RuntimeCapabilities],
    ) -> ExecutionPlan:
        """Choose only among caller-supplied, freshly measured native runtimes."""
        if not runtime_targets:
            raise ModelCompatibilityError("no native runtime capabilities were supplied")
        if any(not isinstance(target, RuntimeCapabilities) for target in runtime_targets):
            raise ModelCompatibilityError("runtime_targets must contain RuntimeCapabilities objects")
        if descriptor.estimated_working_set_bytes < 1:
            raise ModelCompatibilityError(
                "working-set estimate is missing; calculate a conservative positive byte estimate before planning"
            )
        if not descriptor.tensor_dtypes:
            raise ModelCompatibilityError(
                "tensor dtype inventory is missing; inspect Safetensors headers before planning"
            )
        if not descriptor.required_operators:
            raise ModelCompatibilityError(
                "required operator inventory is missing; validate the model graph before planning"
            )
        adapter = self.resolve(descriptor)
        caps = adapter.capabilities
        rejected: list[str] = []
        for target in runtime_targets:
            if target.backend == "cpu" and not caps.native_cpu:
                rejected.append("CPU: adapter has no native CPU graph")
                continue
            if target.backend == "vulkan" and not caps.native_vulkan:
                rejected.append("Vulkan: adapter has no qualified native Vulkan graph")
                continue
            if (
                target.runtime_abi < caps.runtime_abi_min
                or (caps.runtime_abi_max is not None and target.runtime_abi > caps.runtime_abi_max)
            ):
                rejected.append(f"{target.backend}: runtime ABI {target.runtime_abi} is incompatible")
                continue
            missing_ops = sorted(set(descriptor.required_operators) - set(target.operators))
            if missing_ops:
                rejected.append(
                    f"{target.backend}: runtime lacks operators " + ", ".join(missing_ops)
                )
                continue
            if descriptor.tensor_dtypes and not target.supported_dtypes:
                rejected.append(f"{target.backend}: runtime did not declare supported tensor dtypes")
                continue
            if target.supported_dtypes:
                missing_dtypes = sorted(
                    set(descriptor.tensor_dtypes) - set(target.supported_dtypes)
                )
                if missing_dtypes:
                    rejected.append(
                        f"{target.backend}: runtime lacks dtypes " + ", ".join(missing_dtypes)
                    )
                    continue
            if descriptor.estimated_working_set_bytes > target.memory_budget_bytes:
                rejected.append(
                    f"{target.backend}: working set {descriptor.estimated_working_set_bytes} "
                    f"exceeds safe budget {target.memory_budget_bytes}"
                )
                continue
            if descriptor.requires_streaming_weights and not target.supports_streaming_weights:
                rejected.append(f"{target.backend}: runtime cannot stream model weights")
                continue
            return ExecutionPlan(
                adapter_id=adapter.adapter_id,
                adapter_version=str(adapter.adapter_version),
                backend=target.backend,
                runtime_abi=target.runtime_abi,
                estimated_working_set_bytes=descriptor.estimated_working_set_bytes,
                reason="adapter, operator, dtype, ABI, streaming and memory checks passed",
            )
        raise ModelCompatibilityError(
            "no supplied native runtime can execute this model: " + "; ".join(rejected)
        )

    def list_adapters(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))


class UniversalModelFactory:
    """High-level inspector, explainable adapter resolver and native planner."""

    def __init__(self, registry: AdapterRegistry | None = None) -> None:
        self.registry = registry or AdapterRegistry()

    def inspect(self, model_id: str, config: Mapping[str, Any], **metadata: Any) -> ModelInspection:
        return inspect_model_config(model_id, config, **metadata)

    def explain(self, inspection: ModelInspection) -> dict[str, Any]:
        report = self.registry.explain(inspection.descriptor)
        report["inspection_warnings"] = list(inspection.warnings)
        report["detection_evidence"] = list(inspection.detection.evidence)
        report["detection_confidence"] = inspection.detection.confidence
        return report

    def resolve(self, inspection: ModelInspection) -> ArchitectureAdapter:
        return self.registry.resolve(inspection.descriptor)

    def plan_execution(
        self, inspection: ModelInspection, runtime_targets: Sequence[RuntimeCapabilities]
    ) -> ExecutionPlan:
        return self.registry.plan_execution(inspection.descriptor, runtime_targets)


def model_ir_envelope(
    descriptor: ModelDescriptor,
    *,
    adapter_id: str,
    adapter_version: str,
    runtime_abi: str,
    tensor_manifest: list[dict[str, Any]],
    assets: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a versioned IR envelope and reject ambiguous tensor inventories."""
    if not descriptor.model_id.strip() or not runtime_abi.strip():
        raise ModelCompatibilityError("model_id and runtime_abi are required")
    if not adapter_id.strip() or not adapter_version.strip():
        raise ModelCompatibilityError("adapter_id and adapter_version are required")
    if not tensor_manifest:
        raise ModelCompatibilityError("a Model IR must declare its tensor inventory")
    seen: set[str] = set()
    for item in tensor_manifest:
        if not isinstance(item, Mapping):
            raise ModelCompatibilityError("each tensor manifest entry must be an object")
        name = item.get("name", item.get("tensor_name"))
        if not isinstance(name, str) or not name.strip():
            raise ModelCompatibilityError("each tensor manifest entry needs a non-empty name")
        if name in seen:
            raise ModelCompatibilityError(f"duplicate tensor in Model IR: {name}")
        seen.add(name)
        shape = item.get("shape")
        if shape is not None and (
            not isinstance(shape, (list, tuple))
            or any(isinstance(dim, bool) or not isinstance(dim, int) or dim < 0 for dim in shape)
        ):
            raise ModelCompatibilityError(f"invalid tensor shape for {name}")
        digest = item.get("sha256")
        if digest is not None and (
            not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest.lower())
        ):
            raise ModelCompatibilityError(f"invalid SHA-256 digest for {name}")
    return {
        "schema": "sifo.model-ir/v1",
        "model": {
            "id": descriptor.model_id,
            "architecture": descriptor.architecture,
            "model_type": descriptor.model_type,
            "family": descriptor.family,
            "task": descriptor.task,
            "modalities": list(descriptor.modalities),
            "source_format": descriptor.source_format,
            "source_revision": descriptor.source_revision,
            "license": descriptor.license_id,
            "config_sha256": descriptor.config_sha256,
            "tensor_dtypes": list(descriptor.tensor_dtypes),
            "quantization": descriptor.quantization,
        },
        "adapter": {"id": adapter_id, "version": adapter_version},
        "runtime_abi": runtime_abi,
        "tensors": tensor_manifest,
        "assets": assets or {},
    }
