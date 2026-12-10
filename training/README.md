# SIFO SQLite-Git planner corpus

The JSONL file is a seed instruction corpus in chat-message/completion form.
It includes safe read/write plans and negative examples. It is not a trained
adapter and is not proof of model specialization.

Expand with reviewed real workflows, malformed outputs, path traversal,
approval bypass, permission escalation, and held-out evaluations. Never train
the model to output shell strings. Runtime validation and policy remain
authoritative. The 2 GB RAM/VRAM target is for constrained inference, not
fine-tuning; training needs a separately provisioned host.

## Run a reproducible LoRA experiment

On a machine with sufficient memory and a supported PyTorch CUDA/ROCm device:

```bash
pip install -e '.[training]'
python training/train_lora.py --revision <40-character-base-model-commit-sha>
```

The script pins the base revision, uses the checked-in chat template, masks
prompt tokens from the loss, holds out evaluation examples, enables gradient
checkpointing, and writes a training manifest with the dataset SHA-256 and
training parameters. It saves a PEFT adapter only; it does not merge it,
import it into SQLite, or create an Ollama model.

Ollama's Vulkan backend is not a PyTorch training backend. The script refuses
CPU training unless --allow-cpu is explicitly supplied. The 2 GB RAM / 2 GB
VRAM target is not a fine-tuning guarantee.
