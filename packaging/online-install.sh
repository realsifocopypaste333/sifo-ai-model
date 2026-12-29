#!/usr/bin/env bash
set -Eeuo pipefail
cat >&2 <<'NOTICE'
SIFO legacy installer disabled.

This installer previously installed a llama.cpp-backed runtime. That is NOT the
required SIFO SQLite-Git native inference engine and must not be installed as
the final product.

The native SQLite-Git inference runtime is under development. No legacy model,
llama.cpp binary, GGUF/FUSE bridge, or Ollama-backed runtime will be installed.
Your existing Ollama installation has not been changed.

For the current implementation plan, see:
  https://github.com/realsifocopypaste333/sifo-ai-model/blob/olmo3-1b-stage4-sft/ROADMAP.md
NOTICE
exit 78
