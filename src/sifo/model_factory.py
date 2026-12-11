"""Versioned, architecture-neutral SIFO model contracts and adapter registry.

The registry is deliberately fail-closed: recognizing a model family does not
mean that a native execution adapter has been implemented for it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


class ModelCompatibilityError(ValueError):
    """A model cannot be safely mapped to the requested SIFO adapter."""


@dataclass(frozen=True)
class ModelDescriptor:
    model_id: str
    architecture: str
    model_type: str
    task: str
    modalities: tuple[str, ...]
    source_format: str
    config: dict[str, Any] = field(default_factory=dict)
    source_revision: str | None = None
    license_id: str | None = None


@dataclass(frozen=True)
class AdapterCapabilities:
    family: str
    tasks: tuple[str, ...]
    modalities: tuple[str, ...]
    source_formats: tuple[str, ...]
    native_cpu: bool = False
    native_vulkan: bool = False
    supports_streaming_weights: bool = True


class ArchitectureAdapter(Protocol):
    adapter_id: str
    adapter_version: str
    capabilities: AdapterCapabilities

    def validate(self, descriptor: ModelDescriptor) -> None: ...

    def build_model_ir(self, descriptor: ModelDescriptor) -> dict[str, Any]: ...


class AdapterRegistry:
    """Explicit adapter registry; no generic or external-runtime fallback."""

    def __init__(self) -> None:
        self._adapters: dict[str, ArchitectureAdapter] = {}

    def register(self, adapter: ArchitectureAdapter) -> None:
        key = adapter.adapter_id.strip().lower()
        if not key or key in self._adapters:
            raise ModelCompatibilityError(f"invalid or duplicate adapter id: {key!r}")
        self._adapters[key] = adapter

    def get(self, adapter_id: str) -> ArchitectureAdapter:
        try:
            return self._adapters[adapter_id.strip().lower()]
        except KeyError as exc:
            raise ModelCompatibilityError(
                f"no SIFO-native adapter is registered for {adapter_id!r}; "
                "external inference fallback is disabled"
            ) from exc

    def resolve(self, descriptor: ModelDescriptor) -> ArchitectureAdapter:
        candidates = [
            adapter for adapter in self._adapters.values()
            if descriptor.task in adapter.capabilities.tasks
            and set(descriptor.modalities).issubset(adapter.capabilities.modalities)
            and descriptor.source_format in adapter.capabilities.source_formats
        ]
        exact = [
            adapter for adapter in candidates
            if adapter.adapter_id == descriptor.architecture.lower()
        ]
        if len(exact) == 1:
            adapter = exact[0]
        elif len(candidates) == 1:
            adapter = candidates[0]
        elif not candidates:
            raise ModelCompatibilityError(
                f"no compatible SIFO adapter for architecture={descriptor.architecture!r}, "
                f"task={descriptor.task!r}, modalities={descriptor.modalities!r}, "
                f"format={descriptor.source_format!r}"
            )
        else:
            raise ModelCompatibilityError(
                "model adapter resolution is ambiguous; specify an explicit adapter id"
            )
        adapter.validate(descriptor)
        return adapter

    def list_adapters(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))


def model_ir_envelope(
    descriptor: ModelDescriptor,
    *,
    adapter_id: str,
    adapter_version: str,
    runtime_abi: str,
    tensor_manifest: list[dict[str, Any]],
    assets: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create the common, versioned envelope around an adapter-specific graph."""
    if not descriptor.model_id.strip() or not runtime_abi.strip():
        raise ModelCompatibilityError("model_id and runtime_abi are required")
    if not tensor_manifest:
        raise ModelCompatibilityError("a Model IR must declare its tensor inventory")
    return {
        "schema": "sifo.model-ir/v1",
        "model": {
            "id": descriptor.model_id,
            "architecture": descriptor.architecture,
            "model_type": descriptor.model_type,
            "task": descriptor.task,
            "modalities": list(descriptor.modalities),
            "source_format": descriptor.source_format,
            "source_revision": descriptor.source_revision,
            "license": descriptor.license_id,
        },
        "adapter": {"id": adapter_id, "version": adapter_version},
        "runtime_abi": runtime_abi,
        "tensors": tensor_manifest,
        "assets": assets or {},
    }
