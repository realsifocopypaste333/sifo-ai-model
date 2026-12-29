"""Stream a SQLite OLMo 3 checkpoint into an Ollama-importable HF Safetensors folder."""
from __future__ import annotations
import hashlib, json, os, shutil, struct, tempfile
from pathlib import Path
from typing import Any
from sifo.storage.model_store import SQLiteModelStore

MODEL_ID = "olmo3-1b-stage4-instruct"
ASSET_PREFIX = "__asset__/"
DTYPES = {"BOOL","U8","I8","F8_E4M3","F8_E5M2","F16","BF16","I16","U16","F32","I32","U32","F64","I64","U64"}

class OllamaExportError(RuntimeError):
    pass

def export_olmo3_to_safetensors(store: SQLiteModelStore, output_dir: str | Path, *,
    model_id: str = MODEL_ID, max_chunk_bytes: int = 4 * 1024 * 1024,
    overwrite: bool = False) -> dict[str, Any]:
    if max_chunk_bytes < 1:
        raise ValueError("max_chunk_bytes must be positive")
    info = store.model_info(model_id)
    manifest = info["manifest"]
    if manifest.get("model_type") != "olmo3" or manifest.get("architecture") != "Olmo3ForCausalLM":
        raise OllamaExportError("SQLite model is not OLMo 3")
    rows = store.list_tensors(model_id)
    virtual_gguf = manifest.get("virtual_gguf") or {}
    declared_source_assets = manifest.get("asset_files")
    source_asset_names = (
        {item.get("path") for item in declared_source_assets if isinstance(item, dict)}
        if isinstance(declared_source_assets, list) else None
    )
    generated_metadata = virtual_gguf.get("metadata_asset")
    assets = {
        row["tensor_name"][len(ASSET_PREFIX):]: row
        for row in rows
        if row["tensor_name"].startswith(ASSET_PREFIX)
        and row["tensor_name"][len(ASSET_PREFIX):] != generated_metadata
        and (source_asset_names is None or row["tensor_name"][len(ASSET_PREFIX):] in source_asset_names)
    }
    for required in ("config.json", "tokenizer.json"):
        if required not in assets:
            raise OllamaExportError(f"required SQLite asset missing: {required}")
    # Internal runtime records (virtual GGUF tensors, staging data, etc.) are
    # not Hugging Face model weights and must never enter the converter input.
    tensors = [
        row for row in rows
        if not row["tensor_name"].startswith("__")
    ]
    if not tensors:
        raise OllamaExportError("SQLite model has no weight tensors")
    header, offset = {}, 0
    for item in tensors:
        dtype = item["dtype"].upper()
        if dtype not in DTYPES:
            raise OllamaExportError(f"unsupported dtype {dtype}: {item['tensor_name']}")
        name, size = item["tensor_name"], int(item["byte_length"])
        header[name] = {"dtype": dtype, "shape": item["shape"], "data_offsets": [offset, offset + size]}
        offset += size
    header["__metadata__"] = {"format":"pt","sifo.model_id":model_id,
        "sifo.upstream":info["upstream_name"],"sifo.revision":info["upstream_revision"]}
    raw_header = json.dumps(header, separators=(",",":"), ensure_ascii=False).encode()
    raw_header += b" " * ((8 - len(raw_header) % 8) % 8)
    destination = Path(output_dir).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        raise FileExistsError(destination)
    tmp = Path(tempfile.mkdtemp(prefix=f".{destination.name}.tmp-", dir=destination.parent))
    backup = None
    try:
        total = 0
        with (tmp / "model.safetensors").open("wb") as out:
            out.write(struct.pack("<Q", len(raw_header))); out.write(raw_header)
            for item in tensors:
                count = 0
                digest = hashlib.sha256()
                for chunk in store.iter_tensor_chunks(model_id, item["tensor_name"]):
                    view = memoryview(chunk)
                    for start in range(0, len(view), max_chunk_bytes):
                        part = view[start:start + max_chunk_bytes]
                        out.write(part); count += len(part); digest.update(part)
                if count != int(item["byte_length"]):
                    raise OllamaExportError(f"byte count mismatch: {item['tensor_name']}")
                if digest.hexdigest() != item["sha256"]:
                    raise OllamaExportError(f"full tensor checksum mismatch: {item['tensor_name']}")
                total += count
            out.flush(); os.fsync(out.fileno())
        for filename in assets:
            asset_path = tmp.joinpath(*Path(filename).parts)
            asset_path.parent.mkdir(parents=True, exist_ok=True)
            asset_path.write_bytes(store.get_asset_bytes(model_id, filename))
        (tmp / "sifo-export.json").write_text(json.dumps({
            "model_id":model_id,"upstream_name":info["upstream_name"],
            "upstream_revision":info["upstream_revision"],"tensor_count":len(tensors),
            "weight_bytes":total,"format":"safetensors"}, indent=2), encoding="utf-8")
        if destination.exists():
            backup = destination.with_name(destination.name + ".previous")
            if backup.exists(): shutil.rmtree(backup)
            destination.rename(backup)
        tmp.rename(destination)
        if backup: shutil.rmtree(backup)
        return {"model_id":model_id,"output_dir":str(destination),
            "weights_file":str(destination / "model.safetensors"),"tensor_count":len(tensors),
            "asset_count":len(assets),"weight_bytes":total,"upstream_revision":info["upstream_revision"]}
    except Exception:
        if tmp.exists(): shutil.rmtree(tmp, ignore_errors=True)
        if backup and backup.exists() and not destination.exists(): backup.rename(destination)
        raise
