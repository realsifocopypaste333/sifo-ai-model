# SQLite OLMo checkpoint adapter

`SQLiteOLMoCheckpoint` opens a model already imported by `sifo model-import-olmo1b`. It reads the original OLMo config and tokenizer from SQLite, exposes per-layer tensor metadata, and yields verified decompressed tensor chunks without loading all checkpoint tensors into memory.

## Inspect

```bash
sifo model-info --db ~/.local/share/sifo/models/olmo-1b.sqlite3
```

The command reports upstream provenance, OLMo dimensions, and per-layer tensor counts. It deliberately reports `inference_ready: false`: the adapter is a checkpoint reader, not a transformer implementation.

## Tokenization from SQLite

```python
from sifo.storage.model_store import SQLiteModelStore
from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint

store = SQLiteModelStore("olmo-1b.sqlite3")
model = SQLiteOLMoCheckpoint(store, "olmo-1b")
token_ids = model.encode("Hello from SIFO")
text = model.decode(token_ids)
```

Install `tokenizers` through the existing `import` extra. The tokenizer is loaded from the imported `tokenizer.json`; no network download is performed.

## Execution boundary

This adapter does not implement OLMo attention, positional behavior, normalization, MLP, logits projection, sampling, KV cache, or Vulkan dispatch. Do not expose a generation endpoint or claim text generation until those operators are implemented against the exact imported config and validated against a reference implementation. The user's existing Ollama/Vulkan installation is never modified by this component.
