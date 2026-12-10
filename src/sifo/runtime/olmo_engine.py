"""Autoregressive OLMo-1B inference over the SQLite checkpoint.

Implements the original OLMo sequential block: pre-norm attention, fused QKV,
RoPE, causal KV cache, residual path, pre-norm SwiGLU MLP, final norm and
weight-tied logits. Weights are fetched one layer at a time from SQLite.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from typing import Any

import numpy as np

from sifo.runtime.sqlite_checkpoint import CheckpointError, SQLiteOLMoCheckpoint


class InferenceError(RuntimeError):
    """Raised for unsupported checkpoint semantics or invalid generation input."""


def _softmax(values: np.ndarray, axis: int = -1) -> np.ndarray:
    x = values.astype(np.float32, copy=False)
    x = x - np.max(x, axis=axis, keepdims=True)
    np.exp(x, out=x)
    denom = np.sum(x, axis=axis, keepdims=True)
    return x / np.maximum(denom, np.finfo(np.float32).tiny)


def _silu(x: np.ndarray) -> np.ndarray:
    x = x.astype(np.float32, copy=False)
    return x / (1.0 + np.exp(-np.clip(x, -80.0, 80.0)))


class OLMoEngine:
    """Single-request, batch-1 OLMo decoder with an interchangeable matmul backend."""

    def __init__(self, checkpoint: SQLiteOLMoCheckpoint, backend: Any | None = None):
        self.ckpt = checkpoint
        self.backend = backend
        self.config = checkpoint.config
        self.n_layers = int(self.config["n_layers"])
        self.hidden = int(self.config["d_model"])
        self.n_heads = int(self.config["n_heads"])
        self.head_dim = self.hidden // self.n_heads
        self.n_kv_heads = int(
            self.config.get("n_kv_heads")
            or (1 if self.config.get("multi_query_attention", False) else self.n_heads)
        )
        if self.hidden % self.n_heads or self.n_heads % self.n_kv_heads:
            raise InferenceError("invalid OLMo query/KV head dimensions")
        self.max_context = int(self.config["max_sequence_length"])
        self.eos_token_id = int(self.config.get("eos_token_id", -1))
        self.rope_theta = float(self.config.get("rope_theta", 10000.0))
        self.norm_eps = float(self.config.get("layer_norm_eps", 1e-5))
        self.norm_type = str(self.config.get("layer_norm_type", "default"))
        self.activation = str(self.config.get("activation_type", "swiglu"))
        self.block_type = str(self.config.get("block_type", "sequential"))
        self.norm_after = bool(self.config.get("norm_after", False))
        self.weight_tying = bool(self.config.get("weight_tying", True))
        self.embedding_size = int(self.config.get("embedding_size") or self.config.get("vocab_size"))
        self._embedding: np.ndarray | None = None
        self._weight_cache: OrderedDict[str, np.ndarray] = OrderedDict()
        try:
            from sifo.runtime.adaptive import read_linux_ram
            _, available_ram = read_linux_ram()
        except Exception:
            available_ram = 512 * 1024**2
        self._weight_cache_limit = min(1024 * 1024**2, max(0, int(available_ram * 0.30)))
        self._weight_cache_bytes = 0
        self._output_weight: np.ndarray | None = None
        if self.config.get("model_type") != "hf_olmo":
            raise InferenceError("only original hf_olmo checkpoints are supported")
        if self.block_type != "sequential":
            raise InferenceError(f"unsupported OLMo block_type: {self.block_type}")
        if self.activation != "swiglu":
            raise InferenceError(f"unsupported OLMo activation_type: {self.activation}")
        if not self.config.get("rope", False) or self.config.get("alibi", False):
            raise InferenceError("this engine requires RoPE enabled and ALiBi disabled")
        if self.config.get("attention_layer_norm", False):
            raise InferenceError("attention_layer_norm is not implemented for this checkpoint profile")
        if self.config.get("include_bias", False):
            self._bias_enabled = True
        else:
            self._bias_enabled = False

    def _matmul(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        if self.backend is not None:
            return self.backend.matmul(left, right)
        return np.matmul(
            np.asarray(left, dtype=np.float32),
            np.asarray(right, dtype=np.float32),
        )

    def _tensor(self, name: str, *, required: bool = True) -> np.ndarray | None:
        cached = self._weight_cache.pop(name, None)
        if cached is not None:
            self._weight_cache[name] = cached
            return cached
        try:
            array = self.ckpt.tensor_array(name, output_dtype="float16")
        except KeyError:
            if required:
                raise InferenceError(f"checkpoint tensor missing: {name}") from None
            return None
        size = int(array.nbytes)
        if size <= self._weight_cache_limit:
            while self._weight_cache and self._weight_cache_bytes + size > self._weight_cache_limit:
                _, evicted = self._weight_cache.popitem(last=False)
                self._weight_cache_bytes -= int(evicted.nbytes)
            self._weight_cache[name] = array
            self._weight_cache_bytes += size
        return array

    def _linear(self, x: np.ndarray, prefix: str, *, bias: bool | None = None) -> np.ndarray:
        weight = self._tensor(prefix + ".weight")
        assert weight is not None
        result = self._matmul(x.astype(np.float32, copy=False), weight.T)
        use_bias = self._bias_enabled if bias is None else bias
        if use_bias:
            b = self._tensor(prefix + ".bias", required=True)
            assert b is not None
            result = result + b
        return result

    def _norm(self, x: np.ndarray, prefix: str) -> np.ndarray:
        x32 = x.astype(np.float32, copy=False)
        if self.norm_type == "rms":
            denom = np.sqrt(np.mean(x32 * x32, axis=-1, keepdims=True) + self.norm_eps)
            y = x32 / denom
        elif self.norm_type in {"default", "low_precision"}:
            mean = np.mean(x32, axis=-1, keepdims=True)
            var = np.mean((x32 - mean) ** 2, axis=-1, keepdims=True)
            y = (x32 - mean) / np.sqrt(var + self.norm_eps)
        else:
            raise InferenceError(f"unsupported layer_norm_type: {self.norm_type}")
        if self.config.get("layer_norm_with_affine", False):
            weight = self._tensor(prefix + ".weight", required=True)
            assert weight is not None
            y = y * weight
            norm_bias = self.config.get("bias_for_layer_norm")
            if norm_bias is None:
                norm_bias = self.config.get("include_bias", False)
            if norm_bias:
                bias = self._tensor(prefix + ".bias", required=True)
                assert bias is not None
                y = y + bias
        return y.astype(np.float32, copy=False)

    def _rope(self, x: np.ndarray, position: int) -> np.ndarray:
        # OLMo's rotate_half splits the head dimension into two halves.
        half = self.head_dim // 2
        if self.head_dim % 2:
            raise InferenceError("RoPE requires an even head dimension")
        inv = 1.0 / (self.rope_theta ** (np.arange(half, dtype=np.float32) * (2.0 / self.head_dim)))
        angle = position * inv
        cos = np.concatenate((np.cos(angle), np.cos(angle)))
        sin = np.concatenate((np.sin(angle), np.sin(angle)))
        first, second = x[..., :half], x[..., half:]
        rotated = np.concatenate((-second, first), axis=-1)
        return x * cos + rotated * sin

    def _embedding(self) -> np.ndarray:
        if self._embedding is None:
            self._embedding = self._tensor("transformer.wte.weight")
        assert self._embedding is not None
        return self._embedding

    def _embed_token(self, token_id: int, position: int) -> np.ndarray:
        table = self._embedding()
        if token_id < 0 or token_id >= table.shape[0]:
            raise InferenceError(f"token id {token_id} is outside embedding table")
        return table[token_id].astype(np.float32, copy=True)

    def _layer_step(
        self, hidden: np.ndarray, layer_index: int, position: int,
        cache: list[tuple[np.ndarray, np.ndarray]],
    ) -> np.ndarray:
        prefix = f"transformer.blocks.{layer_index}"
        x = hidden
        normed = x if self.norm_after else self._norm(x, prefix + ".attn_norm")
        qkv = self._linear(normed, prefix + ".att_proj")
        clip_qkv = self.config.get("clip_qkv")
        if clip_qkv is not None:
            qkv = np.clip(qkv, -float(clip_qkv), float(clip_qkv))
        q_width = self.hidden
        kv_width = self.n_kv_heads * self.head_dim
        if qkv.shape[-1] != q_width + 2 * kv_width:
            raise InferenceError(
                f"{prefix}.att_proj output width {qkv.shape[-1]} does not match "
                f"configured Q/K/V width {q_width + 2 * kv_width}"
            )
        q_raw, k_raw, v_raw = np.split(qkv, (q_width, q_width + kv_width), axis=-1)
        q = q_raw.reshape(self.n_heads, self.head_dim)
        k = k_raw.reshape(self.n_kv_heads, self.head_dim)
        v = v_raw.reshape(self.n_kv_heads, self.head_dim)
        q = self._rope(q, position)
        k = self._rope(k, position)

        key_store, value_store = cache[layer_index]
        key_store[:, position, :] = k.astype(np.float16)
        value_store[:, position, :] = v.astype(np.float16)
        keys = key_store[:, :position + 1, :].astype(np.float32)
        values = value_store[:, :position + 1, :].astype(np.float32)

        repeat = self.n_heads // self.n_kv_heads
        if repeat != 1:
            keys_for_q = np.repeat(keys, repeat, axis=0)
            values_for_q = np.repeat(values, repeat, axis=0)
        else:
            keys_for_q, values_for_q = keys, values
        scores = np.einsum("hd,htd->ht", q, keys_for_q, optimize=True)
        scores *= 1.0 / math.sqrt(self.head_dim)
        probabilities = _softmax(scores, axis=-1)
        attended = np.einsum("ht,htd->hd", probabilities, values_for_q, optimize=True)
        attended = attended.reshape(1, self.hidden)
        attention_out = self._linear(attended, prefix + ".attn_out")
        if self.norm_after:
            attention_out = self._norm(attention_out, prefix + ".attn_norm")
        x = x + attention_out

        mlp_input = x if self.norm_after else self._norm(x, prefix + ".ff_norm")
        projected = self._linear(mlp_input, prefix + ".ff_proj")
        if projected.shape[-1] % 2:
            raise InferenceError(f"{prefix}.ff_proj width must be even for SwiGLU")
        value, gate = np.split(projected, 2, axis=-1)
        activated = _silu(gate) * value
        mlp_out = self._linear(activated, prefix + ".ff_out")
        if self.norm_after:
            mlp_out = self._norm(mlp_out, prefix + ".ff_norm")
        return x + mlp_out

    def _logits(self, hidden: np.ndarray) -> np.ndarray:
        normalized = self._norm(hidden, "transformer.ln_f")
        if self.weight_tying:
            weight = self._embedding()
        else:
            if self._output_weight is None:
                self._output_weight = self._tensor("transformer.ff_out.weight")
            weight = self._output_weight
        assert weight is not None
        vocab_size = min(int(self.config.get("vocab_size", weight.shape[0])), weight.shape[0])
        output_bias = None
        if not self.weight_tying and self._bias_enabled:
            output_bias = self._tensor("transformer.ff_out.bias", required=True)
            assert output_bias is not None
        # Bound temporary FP32 conversion memory for the large tied embedding matrix.
        # Only a small vocabulary slice is converted/multiplied at a time.
        logits = np.empty(vocab_size, dtype=np.float32)
        vocab_tile = 2048
        for start in range(0, vocab_size, vocab_tile):
            end = min(vocab_size, start + vocab_tile)
            tile_logits = self._matmul(normalized, weight[start:end].T).reshape(-1)
            if output_bias is not None:
                tile_logits = tile_logits + output_bias[start:end]
            logits[start:end] = tile_logits
        if self.config.get("scale_logits", False):
            logits /= math.sqrt(self.hidden)
        return logits

    @staticmethod
    def _sample(
        logits: np.ndarray, *, temperature: float, top_k: int, top_p: float,
        rng: np.random.Generator,
    ) -> int:
        if temperature <= 0:
            return int(np.argmax(logits))
        scores = logits / temperature
        if top_k > 0 and top_k < scores.size:
            indices = np.argpartition(scores, -top_k)[-top_k:]
            scores = scores[indices]
        else:
            indices = np.arange(scores.size)
        order = np.argsort(scores)[::-1]
        sorted_scores = scores[order]
        probs = _softmax(sorted_scores)
        if 0.0 < top_p < 1.0:
            cumulative = np.cumsum(probs)
            keep = max(1, int(np.searchsorted(cumulative, top_p, side="left")) + 1)
            order = order[:keep]
            probs = _softmax(sorted_scores[:keep])
        selected = int(rng.choice(len(order), p=probs))
        return int(indices[order[selected]])

    def generate(
        self, prompt: str, *, max_new_tokens: int = 128, temperature: float = 0.7,
        top_k: int = 50, top_p: float = 0.95, seed: int | None = None,
    ) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if (
            max_new_tokens < 1 or top_k < 0 or not 0.0 <= top_p <= 1.0
            or not math.isfinite(temperature) or temperature < 0
        ):
            raise ValueError("invalid generation parameters")
        input_ids = self.ckpt.encode(prompt)
        if not input_ids:
            raise InferenceError("tokenizer produced an empty prompt")
        if len(input_ids) + max_new_tokens > self.max_context:
            raise InferenceError(
                f"prompt plus generation ({len(input_ids) + max_new_tokens}) exceeds "
                f"model context ({self.max_context}); lower --max-tokens"
            )
        rng = np.random.default_rng(seed)
        cache_length = len(input_ids) + max_new_tokens
        kv_cache = [
            (np.empty((self.n_kv_heads, cache_length, self.head_dim), dtype=np.float16),
             np.empty((self.n_kv_heads, cache_length, self.head_dim), dtype=np.float16))
            for _ in range(self.n_layers)
        ]
        logits = None
        # Token-at-a-time prefill uses the same causal path as decode; no prompt
        # future token can leak into earlier positions and KV cache is populated.
        for position, token_id in enumerate(input_ids):
            hidden = self._embed_token(token_id, position).reshape(1, self.hidden)
            if self.config.get("embedding_layer_norm", False):
                hidden = self._norm(hidden, "transformer.emb_norm")
            for layer_index in range(self.n_layers):
                hidden = self._layer_step(hidden, layer_index, position, kv_cache)
            logits = self._logits(hidden)
        assert logits is not None
        generated: list[int] = []
        for step in range(max_new_tokens):
            next_id = self._sample(
                logits, temperature=temperature, top_k=top_k, top_p=top_p, rng=rng
            )
            generated.append(next_id)
            if next_id == self.eos_token_id or step + 1 == max_new_tokens:
                break
            position = len(input_ids) + step
            hidden = self._embed_token(next_id, position).reshape(1, self.hidden)
            if self.config.get("embedding_layer_norm", False):
                hidden = self._norm(hidden, "transformer.emb_norm")
            for layer_index in range(self.n_layers):
                hidden = self._layer_step(hidden, layer_index, position, kv_cache)
            logits = self._logits(hidden)
        return self.ckpt.decode(input_ids + generated)
