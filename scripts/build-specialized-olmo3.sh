#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\n' 'RETIRED: this script launched LoRA training and then invoked the retired llama.cpp/Ollama conversion path; this target is pretrained-only.' >&2
printf '%s\n' 'No model/database, Ollama service, Vulkan configuration or user data was changed.' >&2
printf '%s\n' 'Use the SIFO-native SQLite path documented in docs/models/OLMO3-1B-OLLAMA.md.' >&2
exit 78
