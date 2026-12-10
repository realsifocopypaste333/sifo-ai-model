# Operations

## Safe first run
```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
sifo init
sifo doctor
sifo db-check
sifo ollama status
```

These commands do not alter an existing Ollama installation or Vulkan configuration.

## Git hygiene
Never commit .venv, SQLite runtime files, secrets, model weights, Hugging Face caches, or downloaded artifacts. Review `git status --short` before every commit.

## Testing
```bash
ruff check .
pytest -q
```
