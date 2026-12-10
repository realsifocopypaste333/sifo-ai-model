# Importing pretrained OLMo 1B into SQLite

This stage imports the original pretrained Hugging Face checkpoint for
`allenai/OLMo-1B`. It does not initialize random weights, convert to GGUF,
or change the user's Ollama/Vulkan installation.

## 1. Download a pinned snapshot

Use the exact 40-character commit SHA selected for the model and preserve it
in the project manifest. Downloading is intentionally a separate operation;
the importer itself performs no network access.

Example using the Hugging Face CLI (replace the revision with the pinned SHA):

```bash
python -m pip install -e '.[import]'
hf download allenai/OLMo-1B \
  --revision <40-character-commit-sha> \
  --local-dir ./artifacts/olmo-1b
```

Do not commit the downloaded checkpoint. The repository ignores Safetensors
files and local model artifacts.

## 2. Import into the SQLite model store

```python
from sifo.importers.olmo_safetensors import import_olmo1b_safetensors
from sifo.storage.model_store import SQLiteModelStore

store = SQLiteModelStore(
    "/var/lib/sifo/models/olmo-1b.sqlite3",
    chunk_bytes=4 * 1024 * 1024,
)

result = import_olmo1b_safetensors(
    store,
    "./artifacts/olmo-1b",
    model_id="olmo-1b",
    upstream_revision="<40-character-commit-sha>",
    license_id="Apache-2.0",
    read_bytes=4 * 1024 * 1024,
)
print(result)
```

The checkpoint directory must contain the original OLMo 1B `config.json`
and either one Safetensors file or a standard
`model.safetensors.index.json` plus its shards. The importer validates the
architecture and model type before ingesting tensors.

## 3. Memory behavior and current limits

- Tensor data is read in bounded first-axis slices, then split into SQLite
  chunks by the store.
- Each tensor is written in its own SQLite transaction. Re-running the import
  replaces tensors by name, so already imported data is safe to overwrite.
- This is **rerunnable ingestion**, not yet a persisted job/checkpoint resume
  system. A rerun currently scans and imports the tensor catalog again.
- A row larger than the configured read target can exceed that target for one
  slice. Current OLMo 1B matrix row sizes are expected to be much smaller than
  a multi-megabyte target; actual peak memory still needs measurement.
- The importer preserves source tensor dtype and bytes. It does not quantize.
- Tensor and asset chunks are compressed independently with Zstandard inside SQLite BLOBs; there is no separate `.data` file. Install the `import` extra to enable this codec.
- The tokenizer/config assets are stored as reserved tensor names beginning
  with `__asset__/`.
- This stage does not perform inference. The layer loader, quantization,
  bounded LRU, KV cache, and actual OLMo forward/generation path remain later
  acceptance gates.

## 4. Verify imported weights

```python
for tensor in store.list_tensors("olmo-1b"):
    if not tensor["tensor_name"].startswith("__asset__/"):
        store.verify_tensor("olmo-1b", tensor["tensor_name"])
```

The current verifier checks each chunk and the complete tensor checksum.
A full model verification reads all stored tensor data and therefore takes
time and disk I/O, but does not require holding the whole model in RAM.
