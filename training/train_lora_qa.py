"""LoRA fine-tuning for reviewed SIFO question/answer datasets.

This is separate from training/train_lora.py, which specialises the constrained
SQLite-Git action planner. QA training never changes the canonical model database.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any

BASE_MODEL = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"


def _normalise_question(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(value.split())


def _question_hash(record: dict[str, Any]) -> str:
    messages = record["messages"]
    question = next(
        (message["content"] for message in reversed(messages) if message["role"] == "user"),
        "",
    )
    return hashlib.sha256(_normalise_question(question).encode("utf-8")).hexdigest()


def load_records(path: str | Path, *, minimum: int = 1) -> list[dict[str, Any]]:
    source = Path(path)
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{source}:{line_no}: invalid JSON: {exc}") from exc
        if not isinstance(item, dict):
            raise SystemExit(f"{source}:{line_no}: each record must be an object")
        messages, completion = item.get("messages"), item.get("completion")
        if not isinstance(messages, list) or not messages or not isinstance(completion, str):
            raise SystemExit(f"{source}:{line_no}: expected messages[] and completion string")
        if not completion.strip() or len(completion) > 200_000:
            raise SystemExit(f"{source}:{line_no}: completion must be non-empty and at most 200,000 chars")
        if any(
            not isinstance(message, dict)
            or message.get("role") not in {"system", "user"}
            or not isinstance(message.get("content"), str)
            or not message["content"].strip()
            for message in messages
        ):
            raise SystemExit(f"{source}:{line_no}: messages must be non-empty system/user text")
        if not any(message["role"] == "user" for message in messages):
            raise SystemExit(f"{source}:{line_no}: at least one user message is required")
        rows.append(item)
    if len(rows) < minimum:
        raise SystemExit(f"{source}: need at least {minimum} examples; found {len(rows)}")
    return rows


def validate_split(
    train_rows: list[dict[str, Any]],
    eval_rows: list[dict[str, Any]],
    *,
    min_train: int = 10,
    min_eval: int = 3,
) -> None:
    if len(train_rows) < min_train:
        raise SystemExit(f"Training split needs at least {min_train} examples")
    if len(eval_rows) < min_eval:
        raise SystemExit(f"Evaluation split needs at least {min_eval} examples")
    train_questions = {_question_hash(row) for row in train_rows}
    eval_questions = {_question_hash(row) for row in eval_rows}
    overlap = train_questions & eval_questions
    if overlap:
        raise SystemExit(
            f"Train/eval leakage: {len(overlap)} normalised question(s) appear in both splits"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Train a separate SIFO QA LoRA adapter from reviewed, split JSONL files."
    )
    parser.add_argument("--dataset", "--train-dataset", dest="train_dataset",
                        default="dataset/train.jsonl")
    parser.add_argument("--eval-dataset", default="dataset/eval.jsonl")
    parser.add_argument("--base-model", default=BASE_MODEL)
    parser.add_argument("--revision", required=True,
                        help="immutable 40-character Hugging Face commit SHA")
    parser.add_argument("--output-dir", default="artifacts/sifo-qa")
    parser.add_argument("--overwrite-output", action="store_true")
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--epochs", type=float, default=3)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--min-train-examples", type=int, default=10)
    parser.add_argument("--min-eval-examples", type=int, default=3)
    parser.add_argument("--allow-cpu", action="store_true",
                        help="explicitly allow slow CPU training on a sufficiently large-RAM host")
    parser.add_argument("--merge", action="store_true",
                        help="also create merged standalone weights; requires substantial extra RAM/VRAM")
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9a-fA-F]{40}", args.revision):
        raise SystemExit("--revision must be a 40-character immutable commit SHA")
    if args.max_length < 128 or args.batch_size < 1 or args.gradient_accumulation < 1:
        raise SystemExit("invalid max-length, batch-size, or gradient-accumulation parameter")
    if args.epochs <= 0 or args.learning_rate <= 0:
        raise SystemExit("epochs and learning-rate must be positive")
    if args.min_train_examples < 1 or args.min_eval_examples < 1:
        raise SystemExit("minimum example counts must be positive")

    train_path, eval_path = Path(args.train_dataset).resolve(), Path(args.eval_dataset).resolve()
    if train_path == eval_path:
        raise SystemExit("Training and evaluation datasets must be different files")
    train_rows = load_records(train_path, minimum=args.min_train_examples)
    eval_rows = load_records(eval_path, minimum=args.min_eval_examples)
    validate_split(
        train_rows, eval_rows,
        min_train=args.min_train_examples, min_eval=args.min_eval_examples,
    )

    out = Path(args.output_dir).expanduser().resolve()
    if out.exists() and not args.overwrite_output:
        raise SystemExit(f"Training output already exists: {out}. Use --overwrite-output to replace it.")

    try:
        import torch
        from peft import LoraConfig, TaskType, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
    except ImportError as exc:
        raise SystemExit("Install training dependencies with: pip install -e '.[training]'") from exc

    if not torch.cuda.is_available() and not args.allow_cpu:
        raise SystemExit(
            "No CUDA/ROCm training device detected. Ollama Vulkan is not a PyTorch training "
            "backend. Use a supported training GPU or explicitly pass --allow-cpu."
        )
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(
        args.base_model, revision=args.revision, use_fast=True, fix_mistral_regex=False
    )
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token is None:
            raise SystemExit("Pinned tokenizer has neither pad_token_id nor eos_token")
        tokenizer.pad_token = tokenizer.eos_token
    if not tokenizer.chat_template:
        raise SystemExit("Pinned tokenizer has no chat_template; refusing to invent one")

    if torch.cuda.is_available():
        bf16_supported = bool(getattr(torch.cuda, "is_bf16_supported", lambda: False)())
        dtype = torch.bfloat16 if bf16_supported else torch.float16
    else:
        dtype = torch.float32
    torch.manual_seed(42)
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model, revision=args.revision, torch_dtype=dtype, low_cpu_mem_usage=True
    )
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    lora = LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.05, bias="none",
        task_type=TaskType.CAUSAL_LM, target_modules="all-linear",
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()

    encoded: list[dict[str, list[int]]] = []
    for index, item in enumerate(train_rows + eval_rows, 1):
        prompt = tokenizer.apply_chat_template(
            item["messages"], tokenize=False, add_generation_prompt=True
        )
        full = prompt + item["completion"] + (tokenizer.eos_token or "")
        full_ids = tokenizer(full, add_special_tokens=False)["input_ids"]
        prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
        if len(full_ids) > args.max_length:
            raise SystemExit(
                f"Example {index} exceeds --max-length ({len(full_ids)} > {args.max_length}); "
                "shorten the example or raise --max-length. No answer tokens are silently truncated."
            )
        if len(full_ids) <= len(prompt_ids):
            raise SystemExit(f"Example {index} has no completion tokens after chat templating")
        labels = [-100] * len(prompt_ids) + full_ids[len(prompt_ids):]
        encoded.append({
            "input_ids": full_ids,
            "attention_mask": [1] * len(full_ids),
            "labels": labels,
        })

    if len(encoded) != len(train_rows) + len(eval_rows):
        raise SystemExit("Internal encoding error: example count changed during tokenization")
    train_encoded = encoded[:len(train_rows)]
    eval_encoded = encoded[len(train_rows):]

    class Collator:
        def __call__(self, features: list[dict[str, list[int]]]) -> dict[str, Any]:
            width = max(len(item["input_ids"]) for item in features)
            pad_id = tokenizer.pad_token_id
            if pad_id is None:
                raise ValueError("Tokenizer has no pad_token_id")
            ids, masks, labels = [], [], []
            for item in features:
                pad = width - len(item["input_ids"])
                ids.append(item["input_ids"] + [pad_id] * pad)
                masks.append(item["attention_mask"] + [0] * pad)
                labels.append(item["labels"] + [-100] * pad)
            return {
                "input_ids": torch.tensor(ids, dtype=torch.long),
                "attention_mask": torch.tensor(masks, dtype=torch.long),
                "labels": torch.tensor(labels, dtype=torch.long),
            }

    training_args = TrainingArguments(
        output_dir=str(out),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=args.gradient_accumulation,
        learning_rate=args.learning_rate,
        warmup_ratio=0.03,
        logging_steps=5,
        save_strategy="epoch",
        eval_strategy="epoch",
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        bf16=dtype == torch.bfloat16,
        fp16=dtype == torch.float16,
        optim="adamw_torch",
        report_to="none",
        remove_unused_columns=False,
        seed=42,
        data_seed=42,
        load_best_model_at_end=False,
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_encoded,
        eval_dataset=eval_encoded,
        data_collator=Collator(),
        processing_class=tokenizer,
    )
    trainer.train()
    adapter_dir = out / "adapter"
    trainer.save_model(str(adapter_dir))
    tokenizer.save_pretrained(adapter_dir)

    merged_dir = None
    if args.merge:
        merged = model.merge_and_unload()
        merged_dir = out / "merged_model"
        merged.save_pretrained(merged_dir, safe_serialization=True, max_shard_size="2GB")
        tokenizer.save_pretrained(merged_dir)
        del merged

    manifest = {
        "model_profile": "SIFO QA LoRA",
        "base_model": args.base_model,
        "base_revision": args.revision,
        "train_dataset": str(train_path),
        "train_sha256": hashlib.sha256(train_path.read_bytes()).hexdigest(),
        "eval_dataset": str(eval_path),
        "eval_sha256": hashlib.sha256(eval_path.read_bytes()).hexdigest(),
        "adapter": "PEFT LoRA; r=8; alpha=16; dropout=0.05; target_modules=all-linear",
        "max_length": args.max_length,
        "epochs": args.epochs,
        "seed": 42,
        "batch_size": args.batch_size,
        "gradient_accumulation": args.gradient_accumulation,
        "learning_rate": args.learning_rate,
        "torch_version": torch.__version__,
        "training_examples": len(train_rows),
        "evaluation_examples": len(eval_rows),
        "merged_model": str(merged_dir) if merged_dir else None,
        "note": (
            "This QA adapter is separate from the SQLite-Git orchestrator profile and "
            "the canonical SIFO model database. It is not installed into production automatically."
        ),
    }
    (out / "training_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "adapter_dir": str(adapter_dir),
        "merged_model_dir": str(merged_dir) if merged_dir else None,
        "manifest": str(out / "training_manifest.json"),
        "training_examples": len(train_rows),
        "evaluation_examples": len(eval_rows),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
