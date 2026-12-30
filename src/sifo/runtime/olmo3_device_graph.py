"""GPU-resident OLMo 3 decoder layer graph.

The CPU reference remains the correctness oracle. This graph accepts an
explicit SQLite-backed projector and resident layer vectors; no tensor payload
is converted to NumPy inside the graph. Weight streaming and upload policy are
owned by the projector callback.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

import numpy as np

from .device_kv_cache import DeviceKVCache
from .device_tensor import DeviceTensor
from .olmo3_native import OLMo3Profile


class OLMo3DeviceGraphError(RuntimeError):
    """The resident OLMo 3 graph cannot safely execute."""


Projection = Callable[[str, DeviceTensor], DeviceTensor]


class OLMo3DeviceGraph:
    """Execute OLMo 3 transformer layers on resident Vulkan tensors.

    project(name, hidden) must read bounded row tiles from SQLite, upload each
    tile as BF16/FP32, execute resident tiled MatMul, and return FP32
    [tokens, output_features] DeviceTensor. It must not read the result back.
    """

    def __init__(
        self,
        backend: Any,
        profile: OLMo3Profile,
        *,
        projector: Projection,
        layer_weights: Mapping[int, Mapping[str, DeviceTensor]],
        final_norm_weight: DeviceTensor,
        rope_frequencies: Mapping[str, DeviceTensor],
        rope_attention_factors: Mapping[str, float],
        context_tokens: int,
        owned_tensors: Iterable[DeviceTensor] = (),
    ) -> None:
        required = (
            "rms_norm_device", "silu_device", "add_device", "multiply_device",
            "add_bias_device", "apply_rope_device", "reshape_device", "cast_device",
        )
        missing = [name for name in required if not callable(getattr(backend, name, None))]
        missing += [name for name in ("matmul_device", "attention_device") if not callable(getattr(backend, name, None))]
        if missing:
            raise OLMo3DeviceGraphError(
                "Vulkan backend is missing resident graph operators: " + ", ".join(missing)
            )
        if not callable(projector):
            raise TypeError("a SQLite-to-DeviceTensor projection callback is required")
        if context_tokens < 1 or context_tokens > profile.max_context:
            raise ValueError("context_tokens must fit the validated OLMo 3 profile")
        if set(layer_weights) != set(range(profile.layers)):
            raise ValueError("resident parameters must cover every OLMo 3 layer")
        if set(rope_frequencies) != set(profile.layer_types):
            raise ValueError("resident RoPE frequencies must cover every layer type")
        if set(rope_attention_factors) != set(profile.layer_types):
            raise ValueError("RoPE attention factors must cover every layer type")

        self.backend = backend
        self.profile = profile
        self.project = projector
        if not isinstance(final_norm_weight, DeviceTensor):
            raise TypeError("final_norm_weight must be a resident DeviceTensor")
        final_norm_weight.require_device(backend.device)
        if final_norm_weight.dtype != np.dtype(np.float32) or final_norm_weight.shape != (profile.hidden_size,):
            raise ValueError("final_norm_weight must be resident FP32 [hidden_size]")
        self.layer_weights = layer_weights
        self.final_norm_weight = final_norm_weight
        self.rope_frequencies = rope_frequencies
        self.rope_attention_factors = dict(rope_attention_factors)
        self.context_tokens = int(context_tokens)
        self._owned_tensors = list(owned_tensors)
        self._caches: list[DeviceKVCache] = []
        self._closed = False
        self._position = 0
        try:
            for _ in range(profile.layers):
                self._caches.append(DeviceKVCache(
                    backend, capacity=context_tokens,
                    kv_heads=profile.kv_heads, head_dim=profile.head_dim,
                ))
        except Exception:
            self.close()
            raise

    @property
    def position(self) -> int:
        return self._position

    def _weight(self, layer: int, name: str) -> DeviceTensor:
        full_name = f"model.layers.{layer}.{name}"
        try:
            tensor = self.layer_weights[layer][full_name]
        except KeyError as exc:
            raise OLMo3DeviceGraphError(f"missing resident parameter {full_name}") from exc
        if not isinstance(tensor, DeviceTensor):
            raise OLMo3DeviceGraphError(f"parameter {full_name} is not a DeviceTensor")
        tensor.require_device(self.backend.device)
        if tensor.dtype != np.dtype(np.float32):
            raise OLMo3DeviceGraphError(f"parameter {full_name} must be resident FP32")
        return tensor

    def _project(self, layer: int, name: str, hidden: DeviceTensor) -> DeviceTensor:
        weight_name = f"model.layers.{layer}.{name}.weight"
        output = self.project(weight_name, hidden)
        if not isinstance(output, DeviceTensor):
            raise OLMo3DeviceGraphError(f"projector returned a non-device result for {weight_name}")
        output.require_device(self.backend.device)
        if output.dtype != np.dtype(np.float32) or output.ndim != 2:
            raise OLMo3DeviceGraphError(f"{weight_name} must return FP32 [tokens,features]")
        bias_name = f"model.layers.{layer}.{name}.bias"
        bias = self.layer_weights[layer].get(bias_name)
        if bias is not None:
            bias.require_device(self.backend.device)
            biased = self.backend.add_bias_device(output, bias)
            output.close()
            output = biased
        return output

    def _reshape(self, tensor: DeviceTensor, shape: tuple[int, ...]) -> DeviceTensor:
        result = self.backend.reshape_device(tensor, shape)
        if not isinstance(result, DeviceTensor) or result.shape != shape:
            raise OLMo3DeviceGraphError("resident reshape returned an invalid shape")
        result.require_device(self.backend.device)
        return result

    def _run_layer(self, index: int, hidden: DeviceTensor, position: int) -> DeviceTensor:
        p = self.profile
        owned: list[DeviceTensor] = []
        result = None

        def own(tensor: DeviceTensor) -> DeviceTensor:
            owned.append(tensor)
            return tensor

        try:
            prefix = "self_attn."
            q0 = own(self._project(index, prefix + "q_proj", hidden))
            k0 = own(self._project(index, prefix + "k_proj", hidden))
            v0 = own(self._project(index, prefix + "v_proj", hidden))
            qn = own(self.backend.rms_norm_device(
                q0, self._weight(index, prefix + "q_norm.weight"), p.rms_norm_eps
            ))
            kn = own(self.backend.rms_norm_device(
                k0, self._weight(index, prefix + "k_norm.weight"), p.rms_norm_eps
            ))
            q = own(self._reshape(qn, (hidden.shape[0], p.attention_heads, p.head_dim)))
            k = own(self._reshape(kn, (hidden.shape[0], p.kv_heads, p.head_dim)))
            v = own(self._reshape(v0, (hidden.shape[0], p.kv_heads, p.head_dim)))
            kind = p.layer_types[index]
            q_rope, k_rope = self.backend.apply_rope_device(
                q, k, self.rope_frequencies[kind],
                start_position=position,
                attention_factor=self.rope_attention_factors[kind],
            )
            own(q_rope)
            own(k_rope)
            k16 = own(self.backend.cast_device(k_rope, np.float16))
            v16 = own(self.backend.cast_device(v, np.float16))
            cache = self._caches[index]
            cache.append(k16, v16, start_position=position)
            context = own(cache.attend(
                q_rope, num_query_heads=p.attention_heads,
                query_start_position=position,
                sliding_window=p.sliding_window if kind == "sliding_attention" else None,
            ))
            context2d = own(self._reshape(context, (hidden.shape[0], p.hidden_size)))
            attention = own(self._project(index, prefix + "o_proj", context2d))
            attention_norm = own(self.backend.rms_norm_device(
                attention, self._weight(index, "post_attention_layernorm.weight"),
                p.rms_norm_eps,
            ))
            residual_out = own(self.backend.add_device(hidden, attention_norm))
            gate = own(self._project(index, "mlp.gate_proj", residual_out))
            up = own(self._project(index, "mlp.up_proj", residual_out))
            activated = own(self.backend.silu_device(gate))
            gated = own(self.backend.multiply_device(activated, up))
            mlp = own(self._project(index, "mlp.down_proj", gated))
            mlp_norm = own(self.backend.rms_norm_device(
                mlp, self._weight(index, "post_feedforward_layernorm.weight"),
                p.rms_norm_eps,
            ))
            result = own(self.backend.add_device(residual_out, mlp_norm))
            return result
        finally:
            for tensor in reversed(owned):
                if tensor is not result and not tensor.closed:
                    tensor.close()

    def forward(self, hidden: DeviceTensor, *, start_position: int | None = None) -> DeviceTensor:
        """Run one causal prefill chunk; return final-layer hidden states on-device."""
        if self._closed:
            raise OLMo3DeviceGraphError("device graph is closed")
        hidden.require_device(self.backend.device)
        if hidden.dtype != np.dtype(np.float32) or hidden.ndim != 2:
            raise ValueError("graph input must be FP32 [tokens,hidden_size]")
        if hidden.shape[1] != self.profile.hidden_size or hidden.shape[0] < 1:
            raise ValueError("graph input shape does not match OLMo 3 profile")
        position = self._position if start_position is None else int(start_position)
        if position != self._position:
            raise OLMo3DeviceGraphError("input positions must be contiguous with graph KV state")
        if position + hidden.shape[0] > self.context_tokens:
            raise OLMo3DeviceGraphError("input chunk exceeds configured context capacity")
        current = hidden
        owns_current = False
        try:
            for layer in range(self.profile.layers):
                next_hidden = self._run_layer(layer, current, position)
                if owns_current:
                    current.close()
                current = next_hidden
                owns_current = True
            # Match the complete decoder output contract: the final model RMSNorm
            # is part of the transformer graph and must remain on the device.
            normalized = self.backend.rms_norm_device(
                current, self.final_norm_weight, self.profile.rms_norm_eps,
            )
            if owns_current:
                current.close()
            current = normalized
            owns_current = True
            self._position += current.shape[0]
            return current
        except Exception:
            if owns_current and not current.closed:
                current.close()
            # A failure can leave some layers with newer KV state than others.
            # Invalidate the request rather than permitting silent cache skew.
            for cache in self._caches:
                cache.reset(start_position=0)
            self._position = 0
            raise

    def reset(self, *, start_position: int = 0) -> None:
        if self._closed:
            raise OLMo3DeviceGraphError("device graph is closed")
        if not 0 <= start_position <= self.context_tokens:
            raise ValueError("reset position is outside context capacity")
        for cache in self._caches:
            cache.reset(start_position=start_position)
        self._position = int(start_position)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        first_error = None
        for cache in self._caches:
            try:
                cache.close()
            except Exception as exc:
                if first_error is None:
                    first_error = exc
        for tensor in self._owned_tensors:
            try:
                tensor.close()
            except Exception as exc:
                if first_error is None:
                    first_error = exc
        self._owned_tensors.clear()
        if first_error is not None:
            raise first_error
