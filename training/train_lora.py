"""LoRA SFT for the SIFO SQLite-Git planner.

Training is intentionally separate from the constrained inference target. It
does not touch Ollama, Vulkan configuration, or the canonical SQLite weights.
"""
from __future__ import annotations
import argparse, hashlib, json, re, shutil
from pathlib import Path

BASE_MODEL = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"
_ACTIONS = {"status", "diff", "log", "branches", "create_branch", "stage",
            "commit", "sqlite_tables", "sqlite_schema", "sqlite_select"}


def _validate_completion(value: str, *, source: Path, line_no: int) -> None:
    try:
        result = json.loads(value)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{source}:{line_no}: completion must be valid JSON: {exc}")
    if not isinstance(result, dict) or set(result) != {"actions"}:
        raise SystemExit(f"{source}:{line_no}: completion must contain only actions")
    actions = result["actions"]
    if not isinstance(actions, list) or len(actions) > 20:
        raise SystemExit(f"{source}:{line_no}: completion actions must contain 1..20 items")
    for action in actions:
        if not isinstance(action, dict) or set(action) != {"action", "args"}:
            raise SystemExit(f"{source}:{line_no}: each action must contain only action and args")
        name, args = action["action"], action["args"]
        if name not in _ACTIONS or not isinstance(args, dict):
            raise SystemExit(f"{source}:{line_no}: unsupported action or invalid args")
        exact = {
            "status": set(), "diff": set(), "log": set(), "branches": set(),
            "create_branch": {"name"}, "stage": {"paths"}, "commit": {"message"},
            "sqlite_tables": {"database"}, "sqlite_schema": {"database", "table"},
            "sqlite_select": {"database", "query"},
        }[name]
        if set(args) != exact:
            raise SystemExit(f"{source}:{line_no}: invalid argument fields for {name}")
        if name.startswith("sqlite_"):
            if not isinstance(args.get("database"), str) or not args["database"].strip():
                raise SystemExit(f"{source}:{line_no}: SQLite action needs an explicit database path")
        if name == "sqlite_select":
            query = args["query"]
            if (not isinstance(query, str) or not query.strip()
                    or ";" in query.strip().rstrip(";")
                    or not re.match(r"^(SELECT|WITH)\\b", query.strip(), re.IGNORECASE)):
                raise SystemExit(f"{source}:{line_no}: sqlite_select must be one read-only SELECT/CTE")
        if name == "create_branch":
            branch = args["name"]
            if (not isinstance(branch, str) or not branch
                    or not branch[0].isalnum()
                    or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._/-" for ch in branch)
                    or ".." in branch or "//" in branch or branch.endswith("/")):
                raise SystemExit(f"{source}:{line_no}: unsafe create_branch name")
        if name == "stage":
            paths = args["paths"]
            if not isinstance(paths, list) or not 1 <= len(paths) <= 100:
                raise SystemExit(f"{source}:{line_no}: stage paths must contain 1..100 entries")
            for path in paths:
                if (not isinstance(path, str) or not path or Path(path).is_absolute()
                        or ".." in Path(path).parts or path.startswith(("-", ":"))
                        or any(ch in path for ch in "*?[]")):
                    raise SystemExit(f"{source}:{line_no}: unsafe stage path")
        if name == "commit" and (
            not isinstance(args["message"], str) or not args["message"].strip()
            or len(args["message"]) > 500
        ):
            raise SystemExit(f"{source}:{line_no}: invalid commit message")


def load_records(path: Path):
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}")
        if not isinstance(item, dict):
            raise SystemExit(f"{path}:{line_no}: each record must be an object")
        messages = item.get("messages")
        if (not isinstance(messages, list) or not messages
                or not isinstance(item.get("completion"), str)):
            raise SystemExit(f"{path}:{line_no}: expected non-empty messages[] and completion string")
        if any(
            not isinstance(message, dict)
            or message.get("role") not in {"system", "user"}
            or not isinstance(message.get("content"), str)
            or not message["content"].strip()
            for message in messages
        ):
            raise SystemExit(f"{path}:{line_no}: messages must contain non-empty system/user text")
        if not any(message["role"] == "user" for message in messages):
            raise SystemExit(f"{path}:{line_no}: at least one user message is required")
        _validate_completion(item["completion"], source=path, line_no=line_no)
        rows.append(item)
    if len(rows) < 10:
        raise SystemExit("At least 10 reviewed examples are required")
    return rows

def main():
    parser=argparse.ArgumentParser(description="Fine-tune an OLMo3 LoRA adapter for typed SIFO planning")
    parser.add_argument("--dataset",default="training/sqlite_git_orchestration.jsonl")
    parser.add_argument("--base-model",default=BASE_MODEL)
    parser.add_argument("--revision",required=True,help="immutable 40-character Hugging Face commit SHA")
    parser.add_argument("--output-dir",default="artifacts/sifo-sqlite-git-orchestrator")
    parser.add_argument("--skip-merge",action="store_true",help="save only the LoRA adapter; do not create merged model weights")
    parser.add_argument("--overwrite-output",action="store_true",help="replace the existing training output directory")
    parser.add_argument("--max-length",type=int,default=1024)
    parser.add_argument("--epochs",type=float,default=3)
    parser.add_argument("--batch-size",type=int,default=1)
    parser.add_argument("--gradient-accumulation",type=int,default=16)
    parser.add_argument("--learning-rate",type=float,default=2e-4)
    parser.add_argument("--allow-cpu",action="store_true",help="explicitly allow CPU fine-tuning; requires substantial system RAM")
    args=parser.parse_args()
    if len(args.revision)!=40 or any(ch not in "0123456789abcdef" for ch in args.revision.lower()):
        raise SystemExit("--revision must be a 40-character immutable commit SHA")
    if args.max_length<128 or args.batch_size<1 or args.gradient_accumulation<1:
        raise SystemExit("invalid training memory/sequence parameters")
    try:
        import torch
        from peft import LoraConfig, TaskType, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
    except ImportError as exc:
        raise SystemExit("Install training dependencies with: pip install -e '.[training]'") from exc

    dataset_path=Path(args.dataset).resolve()
    records=load_records(dataset_path)
    out=Path(args.output_dir).expanduser().resolve()
    if out.exists():
        if not args.overwrite_output:
            raise SystemExit(f"Training output already exists: {out}. Use --overwrite-output to replace it.")
        shutil.rmtree(out)
    out.mkdir(parents=True,exist_ok=True)
    tokenizer=AutoTokenizer.from_pretrained(
        args.base_model,revision=args.revision,use_fast=True,fix_mistral_regex=False
    )
    if tokenizer.pad_token_id is None:
        if tokenizer.eos_token is None:
            raise SystemExit("Pinned tokenizer has neither pad_token_id nor eos_token")
        tokenizer.pad_token = tokenizer.eos_token
    if not tokenizer.chat_template:
        raise SystemExit("Pinned tokenizer has no chat_template; refusing to invent one")
    if not torch.cuda.is_available() and not args.allow_cpu:
        raise SystemExit("No CUDA/ROCm training device detected. Ollama Vulkan is not a PyTorch training backend. Use a supported training GPU or explicitly pass --allow-cpu on a sufficiently large-RAM host.")
    torch.manual_seed(42)
    dtype=(torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported()
           else torch.float16 if torch.cuda.is_available() else torch.float32)
    model=AutoModelForCausalLM.from_pretrained(
        args.base_model,revision=args.revision,torch_dtype=dtype,low_cpu_mem_usage=True
    )
    model.config.use_cache=False
    model.gradient_checkpointing_enable()
    lora=LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,bias="none",
                    task_type=TaskType.CAUSAL_LM,target_modules="all-linear")
    model=get_peft_model(model,lora)
    model.print_trainable_parameters()

    encoded=[]
    for item in records:
        prompt=tokenizer.apply_chat_template(item["messages"],tokenize=False,add_generation_prompt=True)
        answer=item["completion"]+(tokenizer.eos_token or "")
        full=prompt+answer
        full_ids=tokenizer(full,truncation=True,max_length=args.max_length,add_special_tokens=False)["input_ids"]
        prompt_ids=tokenizer(prompt,truncation=True,max_length=args.max_length,add_special_tokens=False)["input_ids"]
        if len(full_ids)<=len(prompt_ids):
            continue
        labels=list(full_ids)
        labels[:min(len(prompt_ids),len(labels))]=[-100]*min(len(prompt_ids),len(labels))
        encoded.append({"input_ids":full_ids,"attention_mask":[1]*len(full_ids),"labels":labels})
    if len(encoded)<10: raise SystemExit("Too few usable prompt/completion examples after tokenization")
    split=max(1,int(len(encoded)*0.2))
    train_rows,eval_rows=encoded[:-split],encoded[-split:]

    class Collator:
        def __call__(self,features):
            width=max(len(x["input_ids"]) for x in features)
            pad=tokenizer.pad_token_id
            if pad is None: raise ValueError("Tokenizer has no pad_token_id")
            ids=[]; masks=[]; labels=[]
            for x in features:
                n=width-len(x["input_ids"])
                ids.append(x["input_ids"]+[pad]*n)
                masks.append(x["attention_mask"]+[0]*n)
                labels.append(x["labels"]+[-100]*n)
            return {"input_ids":torch.tensor(ids,dtype=torch.long),
                    "attention_mask":torch.tensor(masks,dtype=torch.long),
                    "labels":torch.tensor(labels,dtype=torch.long)}

    training_args=TrainingArguments(
        output_dir=str(out),num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=args.gradient_accumulation,
        learning_rate=args.learning_rate,warmup_ratio=0.03,
        logging_steps=5,save_strategy="epoch",eval_strategy="epoch",
        gradient_checkpointing=True,gradient_checkpointing_kwargs={"use_reentrant":False},
        bf16=dtype==torch.bfloat16,fp16=dtype==torch.float16,
        optim="adamw_torch",report_to="none",remove_unused_columns=False,seed=42,data_seed=42,
        load_best_model_at_end=False
    )
    trainer=Trainer(model=model,args=training_args,train_dataset=train_rows,
                    eval_dataset=eval_rows,data_collator=Collator(),processing_class=tokenizer)
    trainer.train()
    adapter_dir=out/"adapter"
    trainer.save_model(str(adapter_dir))
    tokenizer.save_pretrained(adapter_dir)
    merged_dir=None
    if not args.skip_merge:
        # Produce a standalone OLMo 3 checkpoint so SIFO can import the actual
        # specialized weights into SQLite before GGUF conversion for Ollama.
        merged=model.merge_and_unload()
        merged_dir=out/"merged_model"
        merged.save_pretrained(merged_dir,safe_serialization=True,max_shard_size="2GB")
        tokenizer.save_pretrained(merged_dir)
        del merged
    digest=hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    manifest_path=out/"training_manifest.json"
    manifest_path.write_text(json.dumps({
        "model_profile":"SIFO SQLite-Git Orchestrator",
        "base_model":args.base_model,"base_revision":args.revision,
        "dataset":str(dataset_path),"dataset_sha256":digest,
        "adapter":"PEFT LoRA; r=8; alpha=16; dropout=0.05; target_modules=all-linear",
        "max_length":args.max_length,"epochs":args.epochs,"seed":42,
        "batch_size":args.batch_size,"gradient_accumulation":args.gradient_accumulation,
        "learning_rate":args.learning_rate,"torch_version":torch.__version__,
        "training_examples":len(train_rows),"evaluation_examples":len(eval_rows),
        "merged_model":str(merged_dir) if merged_dir else None,
        "note":"The merged_model directory contains standalone specialized weights when merge is enabled. Import that directory into a separate SQLite model_id, then export it to GGUF for the existing Ollama Vulkan runtime. PyTorch training is separate from Ollama Vulkan."
    },indent=2)+"\n",encoding="utf-8")
    if merged_dir:
        import shutil
        shutil.copy2(manifest_path,merged_dir/"sifo_training_manifest.json")
    print(json.dumps({"adapter_dir":str(adapter_dir),"merged_model_dir":str(merged_dir) if merged_dir else None,"manifest":str(out/"training_manifest.json"),
                      "training_examples":len(train_rows),"evaluation_examples":len(eval_rows)},indent=2))

if __name__=="__main__": main()
