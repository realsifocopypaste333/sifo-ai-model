from __future__ import annotations

import sys
import types
from types import SimpleNamespace

from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint


class _Store:
    def get_asset_bytes(self, model_id: str, name: str) -> bytes:
        assert model_id == "fixture"
        assert name == "tokenizer.json"
        return b'{"model":{"type":"WordLevel","vocab":{"hello":0}}}'


def _checkpoint(monkeypatch, tokenizer_class):
    module = types.ModuleType("tokenizers")
    module.Tokenizer = tokenizer_class
    monkeypatch.setitem(sys.modules, "tokenizers", module)
    checkpoint = SQLiteOLMoCheckpoint.__new__(SQLiteOLMoCheckpoint)
    checkpoint.store = _Store()
    checkpoint.model_id = "fixture"
    return checkpoint


def test_tokenizers_v1_compiles_once_and_uses_compiled_encode_decode(monkeypatch):
    compiled = SimpleNamespace(
        encode=lambda text: SimpleNamespace(ids=[11, 22]),
        decode=lambda ids, skip_special_tokens=True: "decoded",
    )
    calls = {"load": 0, "compile": 0}

    class EditableTokenizer:
        def compile(self):
            calls["compile"] += 1
            return compiled

    class Tokenizer:
        @classmethod
        def from_str(cls, raw):
            calls["load"] += 1
            assert "WordLevel" in raw
            return EditableTokenizer()

    checkpoint = _checkpoint(monkeypatch, Tokenizer)

    assert checkpoint.encode("hello") == [11, 22]
    assert checkpoint.decode([11, 22]) == "decoded"
    assert calls == {"load": 1, "compile": 1}


def test_tokenizers_0x_keeps_legacy_encode_decode_api(monkeypatch):
    class LegacyTokenizer:
        def encode(self, text):
            return SimpleNamespace(ids=[7, 8])

        def decode(self, ids, skip_special_tokens=True):
            return "legacy-decoded"

    class Tokenizer:
        @classmethod
        def from_str(cls, raw):
            assert "WordLevel" in raw
            return LegacyTokenizer()

    checkpoint = _checkpoint(monkeypatch, Tokenizer)

    assert checkpoint.encode("hello") == [7, 8]
    assert checkpoint.decode([7, 8]) == "legacy-decoded"


def test_webchat_layout_has_bounded_scroll_region_and_zoom_reflow():
    from sifo.runtime.webchat import WEB_CHAT_HTML

    assert "min-height:0;height:100%;overflow:hidden" in WEB_CHAT_HTML
    assert "overflow-y:auto;overflow-x:hidden" in WEB_CHAT_HTML
    assert "function scrollToLatest()" in WEB_CHAT_HTML
    assert 'window.visualViewport.addEventListener("resize",scrollToLatest' in WEB_CHAT_HTML
