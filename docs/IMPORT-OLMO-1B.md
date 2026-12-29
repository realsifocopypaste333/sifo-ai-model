# Legacy: importing original OLMo 1B into SQLite

This guide is retained only for compatibility with the older
`allenai/OLMo-1B` / `hf_olmo` checkpoint. **It is not the primary model
workflow and must not be used for OLMo 3.**

The primary target is now
[ArchSpace-Collection/OLMo3-1B-stage4-instruct](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct),
the OLMo 3 1B Baseline — Stage 4 Instruct SFT checkpoint.

Use [the OLMo 3 model profile](models/OLMO3-1B-OLLAMA.md) and the
`sifo model-import-olmo3` command for that checkpoint. The old
`model-import-olmo1b` command validates `OLMoForCausalLM` and
`model_type=hf_olmo`; it will correctly reject OLMo 3.

Do not delete an existing legacy SQLite database automatically. Keep it
separate from the OLMo 3 database until the user explicitly decides to retire
it. Large model files and databases remain outside Git.
