# SIFO Continuous Learning: Memory, Curation, and QA Training

## What “learning from chat” means

SIFO has three separate mechanisms. They must not be confused:

1. **Conversation history** keeps the current browser's chat history. It is not automatically training data.
2. **Knowledge Memory** stores selected chat messages and approved source material in local SQLite. The native model can retrieve a small set of reviewed notes at answer time. This changes the context, not model weights.
3. **Supervised fine-tuning (LoRA)** trains a separate adapter from curated examples. It can change model behaviour on the kinds of tasks represented in the dataset, but it does not guarantee broader reasoning ability.

A large number of unreviewed conversations is not a quality dataset. Wrong answers, private information, outdated facts, duplicates, and prompt-injection text must not be trained blindly.

## QA data curation

The new \`sifo_data.py\` CLI uses a separate local database, by default \`$SIFO_HOME/learning.sqlite3\`. It does not alter \`knowledge.sqlite3\`, the canonical model store, or the SQLite-Git orchestration corpus.

Add an example. New examples are pending and cannot be exported yet:

\`\`\`bash
python3 sifo_data.py add "What is the capital of Indonesia?" "Jakarta." --source teacher
\`\`\`

Review examples interactively. Approve only answers that are correct, useful, safe to retain, and suitable as a general training example:

\`\`\`bash
python3 sifo_data.py review
python3 sifo_data.py stats
\`\`\`

Import pairs from already reviewed SIFO chat memory. Imported pairs still enter the pending queue and must be reviewed again as question/answer training examples:

\`\`\`bash
python3 sifo_data.py import-memory
python3 sifo_data.py review
\`\`\`

Export only approved examples:

\`\`\`bash
python3 sifo_data.py export dataset --seed 42 --eval-ratio 0.2
\`\`\`

The export writes \`dataset/train.jsonl\`, \`dataset/eval.jsonl\`, and \`dataset/manifest.json\`. It groups identical normalised questions before splitting, so the same question cannot appear in both sets. It requires at least 10 training and 3 evaluation examples. Existing outputs are not overwritten unless \`--overwrite\` is supplied.

## Train a separate QA adapter

Install the optional training dependencies on a machine with enough RAM and a supported PyTorch CUDA/ROCm device:

\`\`\`bash
python -m pip install -e '.[training]'
python training/train_lora_qa.py \\
  --dataset dataset/train.jsonl \\
  --eval-dataset dataset/eval.jsonl \\
  --revision <40-character-base-model-commit-sha> \\
  --output-dir artifacts/sifo-qa
\`\`\`

The existing \`training/train_lora.py\` remains dedicated to typed SQLite-Git orchestration actions. Do not edit its JSON action validator to accept arbitrary text. The QA trainer has its own plain-text completion validator and checks that train/eval questions do not overlap.

The QA trainer:
- requires separate training and evaluation files;
- rejects empty/invalid examples and duplicate question leakage;
- refuses to silently truncate answer tokens when an example exceeds the configured sequence length;
- requires at least 10 training and 3 evaluation examples by default;
- pins the base model to an immutable 40-character revision;
- writes an adapter and a training manifest with dataset hashes;
- leaves the canonical SQLite weights and existing model profile untouched.

LoRA training is optional and is not performed by saving a chat. Ollama's Vulkan inference backend is not a PyTorch training backend. CPU training requires the explicit \`--allow-cpu\` flag and sufficient host RAM. Merging full weights requires the explicit \`--merge\` option because it needs substantial extra memory.

## Evaluate before adoption

Run the separate base-versus-adapter comparison on the held-out evaluation set:

\`\`\`bash
python training/evaluate_qa.py \\
  --dataset dataset/eval.jsonl \\
  --revision <same-40-character-base-model-commit-sha> \\
  --adapter artifacts/sifo-qa/adapter \\
  --output artifacts/sifo-qa/evaluation-predictions.jsonl
\`\`\`

The evaluator records both answers and reports exact-match and token-F1 diagnostics. Those are lexical metrics, not a complete measure of factual correctness, reasoning, safety, or instruction following. Read the prediction file and review representative examples. Keep the adapter separate unless it improves the intended tasks without regressions.

## Safety and privacy rules

- Only examples explicitly approved in the QA review queue are exported.
- Importing an already reviewed memory pair does not auto-approve it for training.
- Rejected examples are never exported.
- The QA curation database is local and has owner-only file permissions on POSIX.
- Keep secrets, credentials, personal data, private identifiers, and copyrighted material without suitable rights out of training data.
- Retrieved memory remains untrusted context; it does not override system/runtime policy.
- A trained model does not replace SIFO's runtime action validation, approval gates, or permission checks.
- A QA adapter is not automatically installed or made the production model.

The goal is a measurable improvement on chosen tasks, not a claim that repeated chatting alone makes a small model generally intelligent.


## Coordinator feedback and safe improvement

Native Chat's coordinator stores explicit Helpful / Needs improvement ratings against an answer route. Ratings use fixed tags and a one-rating-per-route rule; they do not store an extra free-text comment or raw question in the coordinator audit. Aggregate ratings identify answer families that may deserve human review. A family is flagged only after at least five ratings, including at least three needs-work ratings and a helpful rate below 60%.

These signals do not update the answer catalogue, modify system policy, or train model weights. A person must inspect representative failures, create corrected examples, and approve them through the QA review process. Only approved examples are exported to the deterministic train/evaluation split. An adapter is evaluated against held-out examples and remains separate from the canonical model unless an explicit release process promotes it.

The coordinator can also retrieve local reviewed sources first and perform a bounded, sanitised web lookup when evidence is missing or time-sensitive. Web snippets and page extracts are evidence candidates, not automatic truth. This research process does not turn search results into training data or promote them to reviewed Knowledge Memory without the existing explicit consent and review controls.
