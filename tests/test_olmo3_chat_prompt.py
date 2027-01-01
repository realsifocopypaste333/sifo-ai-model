from __future__ import annotations

import pytest

from sifo.runtime.sqlite_checkpoint import CheckpointError, render_olmo3_chat_prompt


OLMO3_INSTRUCT_TEMPLATE = r"""
{%- set has_system = messages|selectattr('role', 'equalto', 'system')|list|length > 0 -%}
{%- if not has_system -%}
{{- '<|im_start|>system\nYou are a helpful function-calling AI assistant. ' -}}
{{- 'You do not currently have access to any functions. <functions></functions><|im_end|>\n' -}}
{%- endif -%}
{%- for message in messages -%}
{%- if message['role'] == 'user' -%}
{{- '<|im_start|>user\n' + message['content'] + '<|im_end|>\n' -}}
{%- endif -%}
{%- if loop.last and add_generation_prompt -%}
{{- '<|im_start|>assistant\n' -}}
{%- endif -%}
{%- endfor -%}
"""


def test_olmo3_prompt_renders_the_template_from_tokenizer_config():
    prompt = render_olmo3_chat_prompt(
        "  Explain GNU/Linux.  ",
        {
            "chat_template": OLMO3_INSTRUCT_TEMPLATE,
            "eos_token": "<|endoftext|>",
        },
    )
    assert prompt == (
        "<|im_start|>system\n"
        "You are a helpful function-calling AI assistant. "
        "You do not currently have access to any functions. "
        "<functions></functions><|im_end|>\n"
        "<|im_start|>user\n"
        "Explain GNU/Linux.<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def test_olmo3_prompt_supports_named_template_entries():
    prompt = render_olmo3_chat_prompt(
        "Hi",
        {
            "chat_template": [
                {"name": "other", "template": "wrong"},
                {"name": "default", "template": "{{ messages[0]['content'] }}"},
            ],
            "eos_token": "<|endoftext|>",
        },
    )
    assert prompt == "Hi"


@pytest.mark.parametrize("prompt", ["", " ", "\n\t"])
def test_olmo3_prompt_rejects_empty_user_messages(prompt):
    with pytest.raises(ValueError, match="non-empty"):
        render_olmo3_chat_prompt(
            prompt,
            {"chat_template": "{{ messages[0]['content'] }}", "eos_token": "<|endoftext|>"},
        )


def test_olmo3_prompt_fails_closed_without_checkpoint_template():
    with pytest.raises(CheckpointError, match="no chat_template"):
        render_olmo3_chat_prompt("Hello", {"eos_token": "<|endoftext|>"})


def test_olmo3_prompt_fails_closed_without_eos_token_metadata():
    with pytest.raises(CheckpointError, match="eos_token"):
        render_olmo3_chat_prompt("Hello", {"chat_template": "{{ messages[0]['content'] }}"})


def test_olmo3_checkpoint_loads_chat_metadata_and_eos_from_sqlite():
    import json

    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint

    class FakeStore:
        def model_info(self, model_id):
            return {"manifest": {"model_type": "olmo3"}}

        def get_asset_bytes(self, model_id, name):
            assets = {
                "config.json": {
                    "model_type": "olmo3",
                    "architectures": ["Olmo3ForCausalLM"],
                    "num_hidden_layers": 1,
                    "hidden_size": 8,
                    "max_position_embeddings": 128,
                    "sliding_window": 64,
                    "eos_token_id": 2,
                },
                "tokenizer_config.json": {
                    "chat_template": OLMO3_INSTRUCT_TEMPLATE,
                    "eos_token": {"content": "<|endoftext|>"},
                    "eos_token_id": 2,
                },
            }
            return json.dumps(assets[name]).encode("utf-8")

    checkpoint = SQLiteOLMo3Checkpoint(FakeStore())
    assert checkpoint.format_chat_prompt("Hello").startswith("<|im_start|>system")
    assert checkpoint.eos_token_id() == 2
