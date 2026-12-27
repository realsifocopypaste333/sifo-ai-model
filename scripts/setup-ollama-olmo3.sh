#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' 'RETIRED: this setup pipeline cloned and built llama.cpp, converted/quantized GGUF and registered a model with stock Ollama.' >&2
printf '%s\n' 'No model/database, Ollama service, Vulkan configuration or user data was changed.' >&2
printf '%s\n' 'Use the SIFO-native SQLite path documented in docs/models/OLMO3-1B-OLLAMA.md.' >&2
exit 78
