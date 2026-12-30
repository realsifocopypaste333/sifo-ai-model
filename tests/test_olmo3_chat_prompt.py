from __future__ import annotations

import pytest

from sifo.cli import format_olmo3_chat_prompt


def test_olmo3_instruct_prompt_uses_checkpoint_chat_protocol():
    prompt = format_olmo3_chat_prompt("  Explain GNU/Linux.  ")
    assert prompt == (
        "<|im_start|>system\n"
        "You are a helpful function-calling AI assistant. "
        "You do not currently have access to any functions. "
        "<functions></functions><|im_end|>\n"
        "<|im_start|>user\n"
        "Explain GNU/Linux.<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def test_olmo3_instruct_prompt_accepts_an_explicit_system_message():
    prompt = format_olmo3_chat_prompt("Hello", system_prompt="Be concise.")
    assert prompt.startswith("<|im_start|>system\nBe concise.<|im_end|>\n")
    assert prompt.endswith("<|im_start|>assistant\n")


@pytest.mark.parametrize("prompt", ["", " ", "\n\t"])
def test_olmo3_instruct_prompt_rejects_empty_user_messages(prompt):
    with pytest.raises(ValueError, match="non-empty"):
        format_olmo3_chat_prompt(prompt)


def test_olmo3_instruct_prompt_rejects_empty_system_message():
    with pytest.raises(ValueError, match="system prompt"):
        format_olmo3_chat_prompt("Hello", system_prompt=" ")
