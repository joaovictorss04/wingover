from __future__ import annotations

import sys
import types

import pytest

from wingover.core.config import AppConfig, Mode, ModelRef
from wingover.providers import factory
from wingover.providers.anthropic import AnthropicChat
from wingover.providers.base import ProviderError
from wingover.providers.defaults import default_roles
from wingover.providers.gemini import GeminiChat
from wingover.providers.openai_compat import OpenAICompatibleChat
from wingover.providers.openai_realtime import OpenAIRealtimeSession


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    """Never touch real environment keys or the Credential Manager in unit tests."""
    store: dict[str, str] = {}
    monkeypatch.setattr(factory, "get_api_key", lambda profile: store.get(profile.name))
    return store


def cfg(mode: Mode) -> AppConfig:
    c = AppConfig(mode=mode)
    c.roles = default_roles(mode)
    return c


def test_local_mode_builds_without_any_key():
    c = cfg(Mode.LOCAL)
    chat = factory.build_chat(c, "tools")
    assert isinstance(chat, OpenAICompatibleChat)
    assert chat.base_url == "http://127.0.0.1:8080/v1" and chat.api_key is None
    assert factory.build_realtime(c) is None


def test_cloud_mode_requires_key_with_clear_error(no_real_keys):
    c = cfg(Mode.CLOUD)
    with pytest.raises(ProviderError, match="no API key for provider profile 'openai'"):
        factory.build_chat(c, "tools")
    no_real_keys["openai"] = "sk-test"
    chat = factory.build_chat(c, "reasoning")
    assert isinstance(chat, OpenAICompatibleChat) and chat.model == "gpt-6.2-sol"
    rt = factory.build_realtime(c)
    assert isinstance(rt, OpenAIRealtimeSession) and rt.language == "pt"


def test_anthropic_and_gemini_profiles(no_real_keys):
    no_real_keys.update({"anthropic": "sk-ant", "gemini": "g-key"})
    c = AppConfig()
    c.roles.tools = ModelRef(profile="anthropic", model="claude-sonnet-5-5")
    c.roles.vision = ModelRef(profile="gemini", model="gemini-3.8-flash")
    assert isinstance(factory.build_chat(c, "tools"), AnthropicChat)
    g = factory.build_chat(c, "vision")
    assert isinstance(g, GeminiChat) and "generativelanguage.googleapis.com" in g.base_url


def test_missing_role_falls_back_to_tools_model():
    c = cfg(Mode.LOCAL)
    c.roles.vision = None
    assert factory.build_chat(c, "vision").model == c.roles.tools.model


def test_speech_specs_are_parsed_and_lazily_imported(monkeypatch, no_real_keys):
    created: dict = {}

    def fake_module(name: str, **classes):
        mod = types.ModuleType(name)
        for cls_name, fn in classes.items():
            setattr(mod, cls_name, fn)
        monkeypatch.setitem(sys.modules, name, mod)

    fake_module(
        "wingover.providers.local_stt",
        FasterWhisperSTT=lambda model_size, models_dir=None: created.setdefault("stt", model_size),
    )
    fake_module(
        "wingover.providers.windows_tts",
        WindowsTTS=lambda voice=None, language="pt-BR": created.setdefault("tts", (voice, language)),
    )
    fake_module(
        "wingover.providers.openai_audio",
        OpenAITranscription=lambda key, model, base: created.setdefault("ostt", (key, model, base)),
        OpenAITTS=lambda key, model, voice, base: created.setdefault("otts", (model, voice)),
    )

    c = cfg(Mode.HYBRID)
    factory.build_stt(c)
    factory.build_tts(c)
    assert created["stt"] == "small" and created["tts"] == (None, "pt-BR")

    no_real_keys["openai"] = "sk-test"
    c.roles.transcription = "openai:gpt-transcribe"
    c.roles.tts = "openai:some-tts-model:marin"
    factory.build_stt(c)
    factory.build_tts(c)
    assert created["ostt"] == ("sk-test", "gpt-transcribe", "https://api.openai.com/v1")
    assert created["otts"] == ("some-tts-model", "marin")

    c.roles.tts = "openai:only-model"
    with pytest.raises(ProviderError, match="invalid tts spec"):
        factory.build_tts(c)
