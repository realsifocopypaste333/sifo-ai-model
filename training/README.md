# SIFO SQLite-Git planner corpus

The JSONL file is a seed instruction corpus in chat-message/completion form.
It includes safe read/write plans and negative examples. It is not a trained
adapter and is not proof of model specialization.

Expand with reviewed real workflows, malformed outputs, path traversal,
approval bypass, permission escalation, and held-out evaluations. Never train
the model to output shell strings. Runtime validation and policy remain
authoritative. The 2 GB RAM/VRAM target is for constrained inference, not
fine-tuning; training needs a separately provisioned host.
