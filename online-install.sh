#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' 'RETIRED: the online installer points to the legacy llama.cpp/GGUF/FUSE package.' >&2
printf '%s\n' 'No installer was downloaded or executed. No model, database, Ollama service or user data was changed.' >&2
printf '%s\n' 'Use the native SQLite workflow documented in docs/models/OLMO3-1B-OLLAMA.md.' >&2
exit 78
