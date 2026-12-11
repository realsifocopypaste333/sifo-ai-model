"""Sandboxed rendering of the chat template shipped with a SIFO model."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence


class ChatTemplateError(RuntimeError):
    """The model chat template is missing or cannot be rendered safely."""


def _token_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("content"), str):
        return value["content"]
    return ""


def render_model_chat_template(
    store: Any,
    model_id: str,
    messages: Sequence[Mapping[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
) -> str:
    """Render model-owned Jinja chat template inside a restricted sandbox."""
    try:
        from jinja2 import StrictUndefined
        from jinja2.sandbox import SandboxedEnvironment
    except ImportError as exc:
        raise ChatTemplateError(
            "chat-template rendering requires Jinja2; install sifo-ai-model[inference]"
        ) from exc
    if not messages:
        raise ChatTemplateError("chat messages cannot be empty")
    normalised = []
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role not in {"system", "user", "assistant"} or not isinstance(content, str):
            raise ChatTemplateError("only system/user/assistant text messages are supported")
        normalised.append({"role": role, "content": content})

    template_text = None
    try:
        template_text = store.get_asset_bytes(model_id, "chat_template.jinja").decode("utf-8")
    except KeyError:
        pass
    try:
        tokenizer_config = json.loads(
            store.get_asset_bytes(model_id, "tokenizer_config.json").decode("utf-8")
        )
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError):
        tokenizer_config = {}
    if not template_text:
        embedded = tokenizer_config.get("chat_template")
        if isinstance(embedded, str):
            template_text = embedded
        elif isinstance(embedded, list):
            preferred = next(
                (item for item in embedded if isinstance(item, dict) and item.get("name") == "default"),
                next((item for item in embedded if isinstance(item, dict)), None),
            )
            if preferred is not None:
                template_text = preferred.get("template")
    if not isinstance(template_text, str) or not template_text.strip():
        raise ChatTemplateError(
            f"model {model_id!r} has no chat_template.jinja or tokenizer_config.chat_template"
        )

    def raise_exception(message: Any) -> None:
        raise ChatTemplateError(str(message))

    environment = SandboxedEnvironment(
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )
    environment.globals["raise_exception"] = raise_exception
    environment.globals["strftime_now"] = lambda fmt: datetime.now(timezone.utc).strftime(fmt)
    environment.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False)
    try:
        template = environment.from_string(template_text)
        rendered = template.render(
            messages=normalised,
            add_generation_prompt=True,
            bos_token=_token_text(tokenizer_config.get("bos_token")),
            eos_token=_token_text(tokenizer_config.get("eos_token")),
            unk_token=_token_text(tokenizer_config.get("unk_token")),
            tools=tools or [],
        )
    except ChatTemplateError:
        raise
    except Exception as exc:
        raise ChatTemplateError(f"model chat template failed to render: {exc}") from exc
    if not rendered.strip():
        raise ChatTemplateError("model chat template rendered an empty prompt")
    return rendered
