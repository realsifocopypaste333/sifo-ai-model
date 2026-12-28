"""Compare base and QA-adapted SIFO checkpoints on a held-out JSONL set.

The reported exact-match and token-F1 values are lexical diagnostics, not a complete
measure of reasoning or factual quality. Review prediction samples before adoption.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from train_lora_qa import load_records


def _normalise(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold(), flags=re.UNICODE))


def _token_f1(reference: str, prediction: str) -> float:
    expected = Counter(_normalise(reference).split())
    actual = Counter(_normalise(prediction).split())
    if not expected and not actual:
        return 1.0
    overlap = sum((expected & actual).values())
    if overlap == 0:
        return 0.0
    precision = overlap / sum(actual.values())
    recall = overlap / sum(expected.values())
    return 2 * precision * recall / (precision + recall)


def _metrics(rows: list[dict[str, str]], field: str) -> dict[str, float]:
    if not rows:
        return {"exact_match": 0.0, "token_f1": 0.0}
    exact = [
        _normalise(item["reference"]) == _normalise(item[field])
        for item in rows
    ]
    return {
        "exact_match": sum(exact) / len(exact),
        "token_f1": sum(_token_f1(item["reference"], item[field]) for item in rows) / len(rows),
    }


def _generate(model: Any, tokenizer: Any, messages: list[dict[str, str]],
              torch: Any, device: Any, max_new_tokens: int) -> str:
    prompt = tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    encoded = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=2048)
    encoded = {key: value.to(device) for key, value in encoded.items()}
    with torch.inference_mode():
        output = model.generate(
            **encoded,
            do_sample=False,
            max_new_tokens=max_new_tokens,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    generated = output[0, encoded["input_ids"].shape[1]:]
    return tokenizer.decode(generated, skip_special_tokens=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare base-model and SIFO QA adapter outputs.")
    parser.add_argument("--dataset", default="dataset/eval.jsonl")
    parser.add_argument("--base-model", default="ArchSpace-Collection/OLMo3-1B-stage4-instruct")
    parser.add_argument("--revision", required=True, help="immutable 40-character base-model SHA")
    parser.add_argument("--adapter", required=True, help="PEFT adapter directory from train_lora_qa.py")
    parser.add_argument("--output", default="artifacts/sifo-qa/evaluation-predictions.jsonl")
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9a-fA-F]{40}", args.revision):
        raise SystemExit("--revision must be a 40-character immutable commit SHA")
    if not 1 <= args.max_new_tokens <= 1024:
        raise SystemExit("--max-new-tokens must be between 1 and 1024")
    records = load_records(args.dataset, minimum=1)
    adapter_path = Path(args.adapter).expanduser()
    if not (adapter_path / "adapter_config.json").is_file():
        raise SystemExit(f"PEFT adapter_config.json was not found in {adapter_path}")
    output_path = Path(args.output).expanduser()
    if output_path.exists() and not args.overwrite:
        raise SystemExit(f"Output already exists: {output_path}. Use --overwrite to replace it.")

    try:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise SystemExit("Install training dependencies with: pip install -e '.[training]'") from exc

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dtype = torch.float16 if device.type == "cuda" else torch.float32
    tokenizer = AutoTokenizer.from_pretrained(
        args.base_model, revision=args.revision, use_fast=True, fix_mistral_regex=False
    )
    if not tokenizer.chat_template:
        raise SystemExit("Pinned tokenizer has no chat_template; refusing to invent one")
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token is None:
            raise SystemExit("Tokenizer has neither pad_token_id nor eos_token")
        tokenizer.pad_token = tokenizer.eos_token
    base = AutoModelForCausalLM.from_pretrained(
        args.base_model, revision=args.revision, torch_dtype=dtype, low_cpu_mem_usage=True
    ).to(device)
    base.eval()

    predictions: list[dict[str, str]] = []
    for item in records:
        predictions.append({
            "question": next(message["content"] for message in reversed(item["messages"])
                             if message["role"] == "user"),
            "reference": item["completion"],
            "base_answer": _generate(
                base, tokenizer, item["messages"], torch, device, args.max_new_tokens
            ),
        })

    adapted = PeftModel.from_pretrained(base, str(adapter_path))
    adapted.eval()
    for index, item in enumerate(records):
        predictions[index]["adapter_answer"] = _generate(
            adapted, tokenizer, item["messages"], torch, device, args.max_new_tokens
        )
    del adapted, base

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for item in predictions:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        handle.flush()
    temporary.replace(output_path)

    report = {
        "examples": len(predictions),
        "base_model": _metrics(predictions, "base_answer"),
        "qa_adapter": _metrics(predictions, "adapter_answer"),
        "predictions": str(output_path.resolve()),
        "warning": (
            "Lexical scores are only diagnostics. Review factual accuracy, safety, "
            "instruction following, and representative samples before using an adapter."
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
