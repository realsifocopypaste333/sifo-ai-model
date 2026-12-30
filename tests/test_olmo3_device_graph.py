from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from sifo.runtime.device_tensor import DeviceTensor
from sifo.runtime.olmo3_device_graph import OLMo3DeviceGraph, OLMo3DeviceGraphError


class _TrackedBuffer:
    def __init__(self) -> None:
        self.destroyed = False

    def destroy(self) -> None:
        self.destroyed = True


def _tensor(device: object, shape: tuple[int, ...], dtype: object) -> tuple[DeviceTensor, _TrackedBuffer]:
    buffer = _TrackedBuffer()
    resolved_dtype = np.dtype(dtype)
    tensor = DeviceTensor(
        buffer=buffer,
        shape=shape,
        dtype=resolved_dtype,
        nbytes=int(np.prod(shape)) * resolved_dtype.itemsize,
        device_identity=id(device),
    )
    return tensor, buffer


def _bare_graph(device: object) -> OLMo3DeviceGraph:
    graph = object.__new__(OLMo3DeviceGraph)
    graph.backend = SimpleNamespace(device=device)
    graph.layer_weights = {0: {}}
    return graph


def test_project_closes_output_when_dtype_contract_fails() -> None:
    device = object()
    output, buffer = _tensor(device, (1, 4), np.float16)
    graph = _bare_graph(device)
    graph.project = lambda _name, _hidden: output

    with pytest.raises(OLMo3DeviceGraphError, match="must return FP32"):
        graph._project(0, "self_attn.q_proj", object())

    assert output.closed
    assert buffer.destroyed


def test_project_closes_output_when_device_ownership_fails() -> None:
    device = object()
    foreign_device = object()
    output, buffer = _tensor(foreign_device, (1, 4), np.float32)
    graph = _bare_graph(device)
    graph.project = lambda _name, _hidden: output

    with pytest.raises(RuntimeError, match="different Vulkan device"):
        graph._project(0, "self_attn.q_proj", object())

    assert output.closed
    assert buffer.destroyed


def test_reshape_closes_output_when_shape_contract_fails() -> None:
    device = object()
    source, _ = _tensor(device, (1, 4), np.float32)
    result, buffer = _tensor(device, (2, 2), np.float32)
    graph = _bare_graph(device)
    graph.backend.reshape_device = lambda _tensor, _shape: result

    with pytest.raises(OLMo3DeviceGraphError, match="invalid shape"):
        graph._reshape(source, (1, 4))

    assert result.closed
    assert buffer.destroyed
    source.close()
