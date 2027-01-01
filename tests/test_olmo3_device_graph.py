from __future__ import annotations

from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from sifo.runtime.device_tensor import DeviceTensor
from sifo.runtime.olmo3_device_graph import OLMo3DeviceGraph, OLMo3DeviceGraphError
from sifo.runtime.olmo3_graph import GenerationCancelledError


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



def test_forward_cancellation_resets_device_kv_state_before_returning() -> None:
    device = object()
    hidden, _ = _tensor(device, (1, 4), np.float32)
    graph = _bare_graph(device)
    graph._closed = False
    graph.profile = SimpleNamespace(hidden_size=4, layers=2, rms_norm_eps=1e-5)
    graph.context_tokens = 8
    graph._position = 0

    class _Cache:
        def __init__(self) -> None:
            self.reset_positions: list[int] = []

        def reset(self, *, start_position: int = 0) -> None:
            self.reset_positions.append(start_position)

    graph._caches = [_Cache(), _Cache()]
    graph._run_layer = lambda *_args: pytest.fail(
        "a pre-cancelled graph must not submit a transformer layer"
    )
    cancelled = Event()
    cancelled.set()

    with pytest.raises(GenerationCancelledError, match="cancelled"):
        graph.forward(hidden, cancel_event=cancelled)

    assert graph.position == 0
    assert all(cache.reset_positions == [0] for cache in graph._caches)
    hidden.close()



def test_forward_layer_callback_observes_each_pre_norm_layer_output():
    device = object()
    initial, _ = _tensor(device, (2, 4), np.float32)
    graph = _bare_graph(device)
    graph._closed = False
    graph.profile = SimpleNamespace(hidden_size=4, layers=2, rms_norm_eps=1e-5)
    graph.context_tokens = 8
    graph._position = 0
    graph._caches = []

    def make_layer(_index, _hidden, _position):
        output, _ = _tensor(device, (2, 4), np.float32)
        return output

    def final_norm(hidden, _weight, _eps):
        output, _ = _tensor(device, hidden.shape, np.float32)
        return output

    graph._run_layer = make_layer
    graph.final_norm_weight = object()
    graph.backend.rms_norm_device = final_norm
    observed = []

    result = graph.forward(
        initial,
        layer_callback=lambda index, value: observed.append((index, value.closed)),
    )

    assert observed == [(0, False), (1, False)]
    assert graph.position == 2
    assert not result.closed
    result.close()
    initial.close()



@pytest.mark.parametrize(
    "fault",
    [
        "missing kernel",
        "allocation failure",
        "dispatch failure",
        "device lost",
    ],
)
def test_forward_propagates_vulkan_fault_and_invalidates_kv_without_cpu_retry(fault):
    device = object()
    hidden, _ = _tensor(device, (1, 4), np.float32)
    graph = _bare_graph(device)
    graph._closed = False
    graph.profile = SimpleNamespace(hidden_size=4, layers=2, rms_norm_eps=1e-5)
    graph.context_tokens = 8
    graph._position = 0

    class Cache:
        def __init__(self):
            self.reset_calls = 0

        def reset(self, *, start_position=0):
            assert start_position == 0
            self.reset_calls += 1

    graph._caches = [Cache(), Cache()]
    callback_calls = []

    def injected_vulkan_failure(*_args):
        raise RuntimeError(f"injected Vulkan {fault}")

    graph._run_layer = injected_vulkan_failure

    with pytest.raises(RuntimeError, match=fault):
        graph.forward(
            hidden,
            layer_callback=lambda *_args: callback_calls.append(True),
        )

    assert graph.position == 0
    assert [cache.reset_calls for cache in graph._caches] == [1, 1]
    assert callback_calls == []
    hidden.close()



def test_forward_closes_layer_output_when_parity_callback_raises():
    device = object()
    initial, _ = _tensor(device, (1, 4), np.float32)
    layer_output, layer_buffer = _tensor(device, (1, 4), np.float32)
    graph = _bare_graph(device)
    graph._closed = False
    graph.profile = SimpleNamespace(hidden_size=4, layers=1, rms_norm_eps=1e-5)
    graph.context_tokens = 4
    graph._position = 0
    graph._caches = []
    graph._run_layer = lambda *_args: layer_output

    with pytest.raises(RuntimeError, match="instrumentation failed"):
        graph.forward(
            initial,
            layer_callback=lambda *_args: (_ for _ in ()).throw(
                RuntimeError("instrumentation failed")
            ),
        )

    assert layer_output.closed
    assert layer_buffer.destroyed
    assert graph.position == 0
    initial.close()
