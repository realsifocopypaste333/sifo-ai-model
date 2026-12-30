from __future__ import annotations

from types import MethodType, SimpleNamespace

import numpy as np
import pytest

from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model


class _Tensor:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _Backend:
    def __init__(self):
        self.tensors = []

    def upload_tensor(self, *_args, **_kwargs):
        tensor = _Tensor()
        self.tensors.append(tensor)
        return tensor

    def cache_stats(self):
        return {
            "dispatches": 0,
            "upload_bytes": 0,
            "readback_bytes": 0,
            "resident_tensor_bytes": 0,
            "device_buffer_bytes": 0,
        }


class _Graph:
    def __init__(self):
        self.tensors = []
        self.closed = False
        self.sampled = 0

    def forward(self, *_args, **_kwargs):
        tensor = _Tensor()
        self.tensors.append(tensor)
        return tensor

    def sample_next_token(self, *_args, **_kwargs):
        self.sampled += 1
        return 2 + self.sampled

    def close(self):
        self.closed = True


def _model(graphs):
    model = SimpleNamespace()
    model.generate_device = MethodType(SQLiteNativeOLMo3Model.generate_device, model)
    model.profile = SimpleNamespace(max_context=16, hidden_size=4)
    model.checkpoint = SimpleNamespace(
        config={"vocab_size": 32},
        decode=lambda ids, skip_special_tokens=True: "".join(chr(96 + int(value)) for value in ids),
    )
    model.output_vocab_size = 32
    model.output_vocab_tensor_name = "lm_head.weight"
    model.embedding_rows = lambda ids: np.ones((len(tuple(ids)), 4), dtype=np.float32)
    model.embedding_row = lambda _token_id: np.ones((4,), dtype=np.float32)

    def create_graph(_backend, *, context_tokens):
        assert context_tokens >= 2
        graph = _Graph()
        graphs.append(graph)
        return graph

    model.create_device_graph = create_graph
    return model


def test_device_generation_repeated_sessions_close_every_owned_tensor_and_emit_timings():
    graphs = []
    model = _model(graphs)
    backend = _Backend()
    timings = []

    for _ in range(2):
        generated = model.generate_device(
            [1],
            backend=backend,
            max_new_tokens=3,
            context_tokens=4,
            rng=np.random.default_rng(7),
            telemetry_callback=timings.append,
        )
        assert len(generated) == 3

    assert len(graphs) == 2
    assert all(graph.closed for graph in graphs)
    assert all(tensor.closed for tensor in backend.tensors)
    assert all(tensor.closed for graph in graphs for tensor in graph.tensors)
    assert [event["operation"] for event in timings].count("prefill") == 2
    assert [event["operation"] for event in timings].count("sampling") == 6
    assert [event["operation"] for event in timings].count("decode_forward") == 4
    assert all(event["elapsed_seconds"] >= 0 for event in timings)
    # Text-visibility telemetry reports user-facing output progress, not GPU work.
    # Restrict transfer/dispatch assertions to runtime operation events.
    gpu_events = [
        event for event in timings
        if event["operation"] not in {"first_visible_character", "last_visible_character"}
    ]
    assert gpu_events
    assert all("dispatches_delta" in event for event in gpu_events)
    assert all("upload_bytes_delta" in event for event in gpu_events)
    assert all("readback_bytes_delta" in event for event in gpu_events)
    assert all("queue_wait_calls_delta" in event for event in gpu_events)
    assert [event["operation"] for event in timings].count("first_visible_character") == 2
    assert [event["operation"] for event in timings].count("last_visible_character") == 2
    assert all(event["generated_characters"] == 3 for event in timings if event["operation"] == "last_visible_character")


def test_device_generation_closes_session_when_timing_callback_raises():
    graphs = []
    model = _model(graphs)
    backend = _Backend()

    def fail_timing(event):
        if event["operation"] == "prefill":
            raise RuntimeError("timing sink failed")

    with pytest.raises(RuntimeError, match="timing sink failed"):
        model.generate_device(
            [1],
            backend=backend,
            max_new_tokens=2,
            context_tokens=3,
            rng=np.random.default_rng(7),
            telemetry_callback=fail_timing,
        )

    assert len(graphs) == 1
    assert graphs[0].closed
    assert all(tensor.closed for tensor in backend.tensors)
    assert all(tensor.closed for tensor in graphs[0].tensors)
