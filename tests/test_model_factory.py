import pytest

from sifo.model_factory import (
    AdapterRegistry, ModelCompatibilityError, ModelDescriptor, model_ir_envelope,
)


class DummyAdapter:
    adapter_id = "example.decoder"
    adapter_version = "1.0.0"

    from sifo.model_factory import AdapterCapabilities
    capabilities = AdapterCapabilities(
        family="decoder-only", tasks=("text-generation",),
        modalities=("text",), source_formats=("safetensors",),
    )

    def validate(self, descriptor):
        if descriptor.config.get("hidden_size") != 64:
            raise ModelCompatibilityError("unsupported hidden size")

    def build_model_ir(self, descriptor):
        return {"graph": "example"}


def test_registry_resolves_only_explicit_compatible_native_adapter():
    registry = AdapterRegistry()
    adapter = DummyAdapter()
    registry.register(adapter)
    descriptor = ModelDescriptor(
        model_id="test-model", architecture="example.decoder",
        model_type="example", task="text-generation", modalities=("text",),
        source_format="safetensors", config={"hidden_size": 64},
    )
    assert registry.resolve(descriptor) is adapter


def test_registry_fails_closed_for_unknown_architecture():
    registry = AdapterRegistry()
    descriptor = ModelDescriptor(
        model_id="x", architecture="unknown", model_type="unknown",
        task="text-generation", modalities=("text",),
        source_format="safetensors",
    )
    with pytest.raises(ModelCompatibilityError, match="no compatible SIFO adapter"):
        registry.resolve(descriptor)


def test_registry_rejects_config_outside_adapter_contract():
    registry = AdapterRegistry()
    registry.register(DummyAdapter())
    descriptor = ModelDescriptor(
        model_id="x", architecture="example.decoder", model_type="example",
        task="text-generation", modalities=("text",),
        source_format="safetensors", config={"hidden_size": 32},
    )
    with pytest.raises(ModelCompatibilityError, match="unsupported hidden size"):
        registry.resolve(descriptor)


def test_model_ir_envelope_is_versioned_and_tracks_provenance():
    descriptor = ModelDescriptor(
        model_id="x", architecture="example.decoder", model_type="example",
        task="text-generation", modalities=("text",),
        source_format="safetensors", source_revision="abc", license_id="Apache-2.0",
    )
    ir = model_ir_envelope(
        descriptor, adapter_id="example.decoder", adapter_version="1.0.0",
        runtime_abi="1", tensor_manifest=[{"name": "w", "sha256": "0" * 64}],
    )
    assert ir["schema"] == "sifo.model-ir/v1"
    assert ir["model"]["source_revision"] == "abc"
