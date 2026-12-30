"""Read-only access to an OLMo checkpoint stored in SQLite.

This module deliberately exposes checkpoint metadata, tokenizer and bounded
tensor streams. It does not pretend that storing weights is equivalent to
executing the OLMo transformer.
"""
from __future__ import annotations

import json
from typing import Any, Iterator

from sifo.storage.model_store import SQLiteModelStore


class CheckpointError(RuntimeError):
    """Raised when the SQLite checkpoint is incomplete or incompatible."""


def render_olmo3_chat_prompt(prompt: str, tokenizer_config: dict[str, Any]) -> str:
    """Render a single user turn with the chat template shipped by this checkpoint."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("chat prompt must be a non-empty string")
    if not isinstance(tokenizer_config, dict):
        raise CheckpointError("tokenizer_config.json must contain a JSON object")
    template = tokenizer_config.get("chat_template")
    if isinstance(template, list):
        named = next(
            (item for item in template if isinstance(item, dict) and item.get("name") == "default"),
            None,
        )
        template = named or next(
            (item for item in template if isinstance(item, dict) and item.get("template")),
            None,
        )
    if isinstance(template, dict):
        template = template.get("template")
    if not isinstance(template, str) or not template.strip():
        raise CheckpointError(
            "the imported OLMo 3 Instruct tokenizer_config.json has no chat_template"
        )
    eos_token = tokenizer_config.get("eos_token")
    if isinstance(eos_token, dict):
        eos_token = eos_token.get("content")
    if not isinstance(eos_token, str) or not eos_token:
        raise CheckpointError(
            "the imported OLMo 3 tokenizer_config.json has no usable eos_token"
        )
    try:
        from jinja2 import Environment
    except ImportError as exc:
        raise CheckpointError(
            "checkpoint chat-template rendering requires the optional 'jinja2' package"
        ) from exc
    environment = Environment(autoescape=False, keep_trailing_newline=True)
    environment.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False)
    try:
        rendered = environment.from_string(template).render(
            messages=[{"role": "user", "content": prompt.strip()}],
            tools=None,
            eos_token=eos_token,
            add_generation_prompt=True,
        )
    except Exception as exc:
        raise CheckpointError(f"cannot render the checkpoint's OLMo 3 chat template: {exc}") from exc
    if not isinstance(rendered, str) or not rendered.strip():
        raise CheckpointError("the checkpoint's OLMo 3 chat template rendered an empty prompt")
    return rendered


class SQLiteOLMoCheckpoint:
    def __init__(self, store: SQLiteModelStore, model_id: str = "olmo-1b"):
        self.store = store
        self.model_id = model_id
        try:
            self.provenance = store.model_info(model_id)
            self.config = json.loads(store.get_asset_bytes(model_id, "config.json"))
            try:
                self.tokenizer_config = json.loads(
                    store.get_asset_bytes(model_id, "tokenizer_config.json")
                )
            except KeyError:
                self.tokenizer_config = {}
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            raise CheckpointError(f"cannot open OLMo checkpoint {model_id!r}: {exc}") from exc
        manifest = self.provenance["manifest"]
        if manifest.get("model_type") != "hf_olmo":
            raise CheckpointError("SQLite model is not an original Hugging Face OLMo checkpoint")
        if "OLMoForCausalLM" not in self.config.get("architectures", []):
            raise CheckpointError("checkpoint architecture must be OLMoForCausalLM")
        self.num_layers = int(self.config.get("n_layers", 0))
        self.hidden_size = int(self.config.get("d_model", 0))
        self.max_context = int(self.config.get("max_sequence_length", 0))
        if min(self.num_layers, self.hidden_size, self.max_context) <= 0:
            raise CheckpointError("OLMo config is missing n_layers, d_model or max_sequence_length")

    def format_chat_prompt(self, prompt: str) -> str:
        """Use the exact chat template imported alongside this model's tokenizer."""
        return render_olmo3_chat_prompt(prompt, self.tokenizer_config)

    def layer_tensors(self, layer_index: int) -> list[dict[str, Any]]:
        if not 0 <= layer_index < self.num_layers:
            raise IndexError(f"layer index out of range: {layer_index}")
        tensors = self.store.list_layer_tensors(self.model_id, layer_index)
        if not tensors:
            raise CheckpointError(f"no tensors imported for layer {layer_index}")
        return tensors

    def iter_tensor(self, tensor_name: str) -> Iterator[bytes]:
        """Yield verified, decompressed SQLite chunks; caller controls buffering."""
        yield from self.store.iter_tensor_chunks(self.model_id, tensor_name)

    def tokenizer(self):
        """Build the fast tokenizer from its SQLite-stored tokenizer.json asset."""
        try:
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise CheckpointError(
                "tokenizer support requires the optional 'tokenizers' package"
            ) from exc
        cached = getattr(self, "_tokenizer_cache", None)
        if cached is not None:
            return cached
        try:
            raw = self.store.get_asset_bytes(self.model_id, "tokenizer.json")
            editable = Tokenizer.from_str(raw.decode("utf-8"))
            # tokenizers 1.x separates the editable Tokenizer configuration
            # from the immutable CompiledTokenizer that performs encode/decode.
            # Older 0.x releases perform both jobs on the Tokenizer itself.
            compile_tokenizer = getattr(editable, "compile", None)
            tokenizer = compile_tokenizer() if callable(compile_tokenizer) else editable
            if not callable(getattr(tokenizer, "encode", None)) or not callable(
                getattr(tokenizer, "decode", None)
            ):
                raise TypeError(
                    "tokenizers object does not expose encode/decode; "
                    "compile() is required by this tokenizers version"
                )
            self._tokenizer_cache = tokenizer
            return tokenizer
        except (KeyError, UnicodeDecodeError, ValueError, TypeError) as exc:
            raise CheckpointError(f"cannot load executable tokenizer.json from SQLite: {exc}") from exc

    def prime_tensor_info_cache(self, rows: Any) -> None:
        """Seed immutable metadata from the checkpoint's existing tensor inventory."""
        cache = getattr(self, "_tensor_info_cache", None)
        if cache is None:
            cache = {}
            self._tensor_info_cache = cache
        for row in rows:
            name = row.get("tensor_name")
            if name:
                cache[name] = {
                    key: row[key]
                    for key in ("dtype", "shape", "layer_index", "byte_length",
                                "chunk_count", "sha256")
                    if key in row
                }

    def tensor_info(self, tensor_name: str) -> dict[str, Any]:
        """Return metadata from the local inventory or one cold SQLite lookup."""
        cache = getattr(self, "_tensor_info_cache", None)
        if cache is None:
            cache = {}
            self._tensor_info_cache = cache
        info = cache.get(tensor_name)
        if info is None:
            fetched = self.store.tensor_info(self.model_id, tensor_name)
            cache[tensor_name] = fetched
            return fetched
        return info

    def tensor_array(self, tensor_name: str, *, output_dtype="float32"):
        """Decode one tensor incrementally, avoiding a second full-size raw-byte copy."""
        try:
            import numpy as np
        except ImportError as exc:
            raise CheckpointError("tensor inference requires the optional numpy package") from exc
        info = self.tensor_info(tensor_name)
        if output_dtype not in {"float32", "float16"}:
            raise ValueError("output_dtype must be float32 or float16")
        dtype = info["dtype"].upper()
        dtypes = {
            "F16": "<f2", "F32": "<f4", "F64": "<f8",
            "I8": "i1", "U8": "u1", "I16": "<i2", "I32": "<i4",
        }
        if dtype != "BF16" and dtype not in dtypes:
            raise CheckpointError(f"unsupported inference tensor dtype: {dtype}")
        count = int(np.prod(info["shape"], dtype=np.int64))
        result = np.empty(count, dtype=output_dtype)
        offset = 0
        item_size = 2 if dtype == "BF16" else np.dtype(dtypes[dtype]).itemsize
        pending = b""
        for raw in self.store.iter_tensor_chunks(self.model_id, tensor_name):
            data = pending + raw
            usable = len(data) - (len(data) % item_size)
            pending = data[usable:]
            if not usable:
                continue
            aligned = data[:usable]
            if dtype == "BF16":
                words = np.frombuffer(aligned, dtype="<u2")
                values = (words.astype(np.uint32) << 16).view(np.float32)
            else:
                values = np.frombuffer(aligned, dtype=dtypes[dtype])
            converted = values.astype(output_dtype, copy=False)
            end_offset = offset + converted.size
            if end_offset > count:
                raise CheckpointError(f"tensor {tensor_name} contains more values than its shape")
            result[offset:end_offset] = converted
            offset = end_offset
        if pending:
            raise CheckpointError(f"tensor {tensor_name} ends in a partial element")
        if offset != count:
            raise CheckpointError(
                f"tensor byte length/shape mismatch for {tensor_name}: {offset} values, expected {count}"
            )
        return result.reshape(info["shape"])

    def tensor_array_range(
        self,
        tensor_name: str,
        start_row: int,
        stop_row: int,
        *,
        output_dtype: str = "float32",
        max_bytes: int = 16 * 1024 * 1024,
    ):
        """Read a bounded row range from a 2-D tensor without materializing the tensor."""
        try:
            import numpy as np
        except ImportError as exc:
            raise CheckpointError("tensor inference requires the optional numpy package") from exc
        if output_dtype not in {"float32", "float16", "bfloat16"}:
            raise ValueError("output_dtype must be float32, float16 or bfloat16")
        if max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        info = self.store.tensor_info(self.model_id, tensor_name)
        shape = info["shape"]
        if len(shape) != 2:
            raise CheckpointError(f"row-range reads require a 2-D tensor: {tensor_name}")
        rows, columns = map(int, shape)
        if not 0 <= start_row <= stop_row <= rows:
            raise ValueError(f"invalid row range [{start_row}, {stop_row}) for {tensor_name}")
        dtype = info["dtype"].upper()
        dtypes = {
            "F16": "<f2", "F32": "<f4", "F64": "<f8",
            "I8": "i1", "U8": "u1", "I16": "<i2", "I32": "<i4",
        }
        if dtype != "BF16" and dtype not in dtypes:
            raise CheckpointError(f"unsupported inference tensor dtype: {dtype}")
        item_size = 2 if dtype == "BF16" else np.dtype(dtypes[dtype]).itemsize
        row_bytes = columns * item_size
        byte_length = (stop_row - start_row) * row_bytes
        if byte_length > max_bytes:
            raise CheckpointError(
                f"requested tensor rows exceed max_bytes ({byte_length} > {max_bytes})"
            )
        raw = self.store.read_tensor_range(
            self.model_id, tensor_name, start_row * row_bytes, byte_length,
            max_read_bytes=max_bytes,
        )
        if output_dtype == "bfloat16" and dtype != "BF16":
            raise CheckpointError("bfloat16 output requires a BF16 source tensor")
        if dtype == "BF16":
            words = np.frombuffer(raw, dtype="<u2")
            if output_dtype == "bfloat16":
                return words.reshape(stop_row - start_row, columns)
            values = (words.astype(np.uint32) << 16).view(np.float32)
        else:
            values = np.frombuffer(raw, dtype=dtypes[dtype])
        if values.size != (stop_row - start_row) * columns:
            raise CheckpointError(f"tensor row range returned an invalid element count: {tensor_name}")
        return values.astype(output_dtype, copy=False).reshape(stop_row - start_row, columns)

    def tensor_array_rows(
        self,
        tensor_name: str,
        row_indices: Any,
        *,
        output_dtype: str = "float32",
        max_bytes: int = 64 * 1024 * 1024,
    ):
        """Gather arbitrary rows from a 2-D checkpoint tensor in bounded batches."""
        try:
            import numpy as np
        except ImportError as exc:
            raise CheckpointError("tensor inference requires the optional numpy package") from exc
        if output_dtype not in {"float32", "float16", "bfloat16"}:
            raise ValueError("output_dtype must be float32, float16 or bfloat16")
        info = self.tensor_info(tensor_name)
        shape = info["shape"]
        if len(shape) != 2:
            raise CheckpointError(f"row gathers require a 2-D tensor: {tensor_name}")
        rows, columns = map(int, shape)
        indices = np.asarray(row_indices, dtype=np.int64).reshape(-1)
        if indices.size and (int(indices.min()) < 0 or int(indices.max()) >= rows):
            raise ValueError(f"row index is outside tensor {tensor_name}")
        dtype = str(info["dtype"]).upper()
        dtypes = {
            "F16": "<f2", "F32": "<f4", "F64": "<f8",
            "I8": "i1", "U8": "u1", "I16": "<i2", "I32": "<i4",
        }
        if dtype != "BF16" and dtype not in dtypes:
            raise CheckpointError(f"unsupported inference tensor dtype: {dtype}")
        if output_dtype == "bfloat16" and dtype != "BF16":
            raise CheckpointError("bfloat16 output requires a BF16 source tensor")
        item_size = 2 if dtype == "BF16" else np.dtype(dtypes[dtype]).itemsize
        row_bytes = columns * item_size
        raw = self.store.read_tensor_rows(
            self.model_id, tensor_name, indices.tolist(), row_bytes,
            max_read_bytes=max_bytes,
        )
        count = int(indices.size) * columns
        if dtype == "BF16":
            words = np.frombuffer(raw, dtype="<u2")
            if output_dtype == "bfloat16":
                return words.reshape(indices.size, columns)
            values = (words.astype(np.uint32) << 16).view(np.float32)
        else:
            values = np.frombuffer(raw, dtype=dtypes[dtype])
        if values.size != count:
            raise CheckpointError(f"tensor row gather returned an invalid element count: {tensor_name}")
        return values.astype(output_dtype, copy=False).reshape(indices.size, columns)

    def encode(self, text: str) -> list[int]:
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        return self.tokenizer().encode(text).ids

    def decode(self, token_ids: list[int], *, skip_special_tokens: bool = True) -> str:
        return self.tokenizer().decode(token_ids, skip_special_tokens=skip_special_tokens)


class SQLiteOLMo3Checkpoint(SQLiteOLMoCheckpoint):
    """Validated read-only view of the selected OLMo 3 checkpoint in SQLite.

    Tensor decoding and tokenizer access reuse the storage-safe primitives
    from the legacy checkpoint class; no legacy OLMo graph assumptions are
    inherited or applied.
    """

    supports_bfloat16_tiles = True

    def __init__(self, store: SQLiteModelStore, model_id: str = "olmo3-1b-stage4-instruct"):
        self.store = store
        self.model_id = model_id
        try:
            self.provenance = store.model_info(model_id)
            self.config = json.loads(store.get_asset_bytes(model_id, "config.json"))
            self.tokenizer_config = json.loads(
                store.get_asset_bytes(model_id, "tokenizer_config.json")
            )
            if not isinstance(self.tokenizer_config, dict):
                raise CheckpointError("SQLite tokenizer_config.json must contain a JSON object")
        except (KeyError, ValueError, json.JSONDecodeError) as exc:
            raise CheckpointError(f"cannot open OLMo 3 checkpoint {model_id!r}: {exc}") from exc
        manifest = self.provenance["manifest"]
        if manifest.get("model_type") != "olmo3" or self.config.get("model_type") != "olmo3":
            raise CheckpointError("SQLite model is not an OLMo 3 checkpoint")
        if "Olmo3ForCausalLM" not in self.config.get("architectures", []):
            raise CheckpointError("checkpoint architecture must be Olmo3ForCausalLM")
        self.num_layers = int(self.config.get("num_hidden_layers", 0))
        self.hidden_size = int(self.config.get("hidden_size", 0))
        self.max_context = int(
            self.config.get("max_position_embeddings")
            or self.config.get("max_sequence_length", 0)
        )
        self.sliding_window = int(self.config.get("sliding_window", 0))
        if min(self.num_layers, self.hidden_size, self.max_context, self.sliding_window) <= 0:
            raise CheckpointError(
                "OLMo 3 config is missing num_hidden_layers, hidden_size, "
                "max_position_embeddings or sliding_window"
            )

    def layer_tensors(self, layer_index: int) -> list[dict[str, Any]]:
        if not 0 <= layer_index < self.num_layers:
            raise IndexError(f"layer index out of range: {layer_index}")
        tensors = self.store.list_layer_tensors(self.model_id, layer_index)
        if not tensors:
            raise CheckpointError(f"no tensors imported for OLMo 3 layer {layer_index}")
        return tensors

    def format_chat_prompt(self, prompt: str) -> str:
        """Render the chat template stored with this OLMo 3 SQLite checkpoint."""
        return render_olmo3_chat_prompt(prompt, self.tokenizer_config)

    def eos_token_id(self) -> int | None:
        """Resolve EOS from SQLite tokenizer metadata, with model config as compatibility fallback."""
        candidates = []
        for metadata in (self.tokenizer_config, self.config):
            value = metadata.get("eos_token_id")
            if isinstance(value, list):
                candidates.extend(value)
            elif value is not None:
                candidates.append(value)
        for value in candidates:
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        eos_token = self.tokenizer_config.get("eos_token")
        if isinstance(eos_token, dict):
            eos_token = eos_token.get("content")
        if isinstance(eos_token, str) and eos_token:
            token_id = self.tokenizer().token_to_id(eos_token)
            if token_id is not None:
                return int(token_id)
        return None

    def verify_integrity(self, *, require_all_layers: bool = True) -> dict[str, Any]:
        """Stream-verify every stored tensor and required asset without loading weights into RAM."""
        rows = self.store.list_tensors(self.model_id)
        if not rows:
            raise CheckpointError("checkpoint contains no tensors")
        names = {row["tensor_name"] for row in rows}
        required_assets = {
            "__asset__/config.json", "__asset__/tokenizer.json",
            "__asset__/tokenizer_config.json",
        }
        missing_assets = sorted(required_assets - names)
        if missing_assets:
            raise CheckpointError(f"checkpoint is missing required assets: {missing_assets}")
        database_integrity = self.store.verify_database_integrity()
        manifest = self.provenance["manifest"]
        asset_manifest = manifest.get("asset_files")
        if not isinstance(asset_manifest, list):
            raise CheckpointError(
                "checkpoint has no complete source asset manifest; re-import the pinned snapshot"
            )
        stored_assets = {
            row["tensor_name"][len("__asset__/"):]: row
            for row in rows if row["tensor_name"].startswith("__asset__/")
        }
        expected_assets = {item.get("path"): item for item in asset_manifest}
        if None in expected_assets:
            raise CheckpointError("SQLite asset manifest contains an entry without a path")
        # The virtual GGUF is a derived runtime artifact, not an upstream HF
        # asset. Permit only its single declared metadata asset.
        virtual_gguf = manifest.get("virtual_gguf")
        generated_assets = set()
        if virtual_gguf is not None:
            if not isinstance(virtual_gguf, dict) or virtual_gguf.get("metadata_asset") != "gguf/metadata.bin":
                raise CheckpointError("SQLite virtual GGUF metadata declaration is invalid")
            generated_assets.add("gguf/metadata.bin")
        if set(stored_assets) != set(expected_assets) | generated_assets:
            raise CheckpointError("SQLite asset inventory does not match the import manifest")
        for filename, expected in expected_assets.items():
            row = stored_assets[filename]
            if int(row["byte_length"]) != int(expected["size_bytes"]):
                raise CheckpointError(f"asset size mismatch: {filename}")
            if row["sha256"] != expected["sha256"]:
                raise CheckpointError(f"asset checksum mismatch: {filename}")
        verified = 0
        total_bytes = 0
        for row in rows:
            try:
                self.store.verify_tensor(self.model_id, row["tensor_name"])
            except Exception as exc:
                raise CheckpointError(
                    f"tensor verification failed for {row['tensor_name']}: {exc}"
                ) from exc
            verified += 1
            total_bytes += int(row["byte_length"])
        layer_counts = {
            str(index): len(self.store.list_layer_tensors(self.model_id, index))
            for index in range(self.num_layers)
        }
        missing_layers = [int(index) for index, count in layer_counts.items() if count == 0]
        if require_all_layers and missing_layers:
            raise CheckpointError(f"checkpoint is missing transformer layers: {missing_layers}")
        try:
            from tokenizers import Tokenizer
            tokenizer_bytes = self.store.get_asset_bytes(self.model_id, "tokenizer.json")
            tokenizer_text = tokenizer_bytes.decode("utf-8")
            editable = Tokenizer.from_str(tokenizer_text)
            # Validate both parsing and the executable API. tokenizers 1.x
            # requires compiling the editable configuration before inference.
            compile_tokenizer = getattr(editable, "compile", None)
            runtime_tokenizer = compile_tokenizer() if callable(compile_tokenizer) else editable
            if not callable(getattr(runtime_tokenizer, "encode", None)) or not callable(
                getattr(runtime_tokenizer, "decode", None)
            ):
                raise ValueError("tokenizer does not provide an executable encode/decode API")
            import json
            tokenizer_data = json.loads(tokenizer_text)
            model_data = tokenizer_data.get("model")
            vocabulary = model_data.get("vocab") if isinstance(model_data, dict) else None
            if not vocabulary:
                raise ValueError("tokenizer vocabulary is empty")
            # Cache the exact compiled tokenizer that passed the runtime self-test.
            # The first chat request will therefore not parse or compile it again.
            self._tokenizer_cache = runtime_tokenizer
            probe_ids = self.encode("SIFO native tokenizer self-test")
            if not isinstance(probe_ids, list) or not probe_ids:
                raise ValueError("tokenizer encode self-test returned no token IDs")
            probe_text = self.decode(probe_ids)
            if not isinstance(probe_text, str) or not probe_text:
                raise ValueError("tokenizer decode self-test returned no text")
        except ImportError as exc:
            raise CheckpointError("full checkpoint verification requires tokenizers") from exc
        except Exception as exc:
            raise CheckpointError(f"tokenizer asset is invalid: {exc}") from exc
        return {
            "ok": True,
            "database_integrity": database_integrity,
            "model_id": self.model_id,
            # verified_tensor_count is kept for compatibility and includes
            # all storage rows; expose the source-weight and asset counts too.
            "verified_tensor_count": verified,
            "verified_storage_entry_count": verified,
            "source_weight_tensor_count": int(manifest.get("tensor_count", 0)),
            "verified_upstream_sha256sum_count": int(
                manifest.get("verified_upstream_sha256sum_count", 0)
            ),
            "verified_bytes": total_bytes,
            "layer_tensor_counts": layer_counts,
            "tokenizer_vocab_size": len(vocabulary),
            "tokenizer_self_test_tokens": len(probe_ids),
            "verified_asset_count": len(asset_manifest),
            "source_file_count": int(manifest.get("source_file_count", 0)),
            "source_bytes": int(manifest.get("source_bytes", 0)),
            "weight_bytes": int(manifest.get("weight_bytes", 0)),
            "upstream_revision": self.provenance["upstream_revision"],
        }
