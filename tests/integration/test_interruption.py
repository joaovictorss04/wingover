"""Talking over the assistant: continuation vs. change of mind, echo filtering, live screen.

Uses the scripted model and FakeDesktop test doubles (no real model, mic or desktop).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.integration.test_agent_loop import ScriptedChat, el, reply

import wingover.orchestrator.session as session_mod
from wingover.audio.frontend import is_probable_echo
from wingover.core.cancellation import CancelToken
from wingover.core.config import AppConfig, VisionSettings
from wingover.orchestrator.session import Session
from wingover.platform.fake import FakeDesktop
from wingover.providers.base import TextPart
from wingover.vision.live import LiveScreen
from wingover.vision.observation import Observer


def user_texts(chat: ScriptedChat) -> list[str]:
    """The request text of each real turn the model saw (warm-up calls excluded)."""
    out = []
    for req in chat.requests:
        last_user = [m for m in req if m.role == "user"][-1]
        text = "".join(p.text for p in last_user.content if isinstance(p, TextPart))
        if text != "ok":
            out.append(text)
    return out


@pytest.fixture
def make_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator:  # type: ignore[type-arg]
    monkeypatch.setenv("WINGOVER_HOME", str(tmp_path))
    sessions: list[Session] = []

    def make(chat: ScriptedChat) -> Session:
        desk = FakeDesktop([FakeDesktop.make_window(0x100, "Documentos", "explorer.exe", [el(1, "Voltar")])])
        s = Session(AppConfig(), desktop=desk, chat=chat, voice=False, hotkeys=False)
        s.start()
        sessions.append(s)
        return s

    yield make
    for s in sessions:
        s.stop()


def two_utterances(s: Session, first: str, second: str, gap: float = 0.15) -> None:
    assert s.loop is not None
    f1 = asyncio.run_coroutine_threadsafe(s.handle_request(first, source="voice"), s.loop)
    time.sleep(gap)
    f2 = asyncio.run_coroutine_threadsafe(s.handle_request(second, source="voice"), s.loop)
    f2.result(10)
    f1.result(10)


def test_pause_mid_sentence_merges_into_one_request(make_session) -> None:  # type: ignore[no-untyped-def]
    chat = ScriptedChat([], delay=0.6)
    s = make_session(chat)
    two_utterances(s, "abre o bloco", "de notas e escreve oi")
    texts = user_texts(chat)
    assert texts[-1].startswith("abre o bloco de notas e escreve oi")
    assert "interrupted" not in texts[-1]


def test_change_of_mind_replaces_the_request(make_session, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(session_mod, "MERGE_WINDOW_S", 0.0)
    chat = ScriptedChat([], delay=0.6)
    s = make_session(chat)
    two_utterances(s, "me fala a previsão do tempo", "esquece, abre a calculadora")
    last = user_texts(chat)[-1]
    assert last.startswith("esquece, abre a calculadora")
    assert "interrupted" in last and "previsão do tempo" in last
    assert s.turns and s.turns[-1].text  # the new request ran to completion


def test_typed_text_never_merges(make_session) -> None:  # type: ignore[no-untyped-def]
    chat = ScriptedChat([], delay=0.6)
    s = make_session(chat)
    assert s.loop is not None
    f1 = asyncio.run_coroutine_threadsafe(s.handle_request("abre o bloco", source="text"), s.loop)
    time.sleep(0.15)
    asyncio.run_coroutine_threadsafe(s.handle_request("de notas", source="text"), s.loop).result(10)
    f1.result(10)
    assert user_texts(chat)[-1].startswith("de notas")


def test_non_visual_request_gets_only_the_window_name(make_session) -> None:  # type: ignore[no-untyped-def]
    chat = ScriptedChat([reply("Quatro.")])
    s = make_session(chat)
    assert s.loop is not None
    fut = asyncio.run_coroutine_threadsafe(s.handle_request("quanto é dois mais dois", source="text"), s.loop)
    fut.result(10)
    text = user_texts(chat)[-1]
    assert "Active window" in text and "Documentos" in text
    assert "[1]" not in text  # no element list for a plain question


@pytest.mark.parametrize(
    ("heard", "spoken", "echo"),
    [
        ("abri o bloco de notas para você", "Pronto, abri o Bloco de Notas para você.", True),
        ("não, abre a calculadora", "Pronto, abri o Bloco de Notas para você.", False),
        ("sim", "Posso apagar o arquivo? Diga sim ou não.", False),  # short replies always pass
        ("para", "Vou parar agora.", False),
        ("qualquer coisa aqui", "", False),
    ],
)
def test_echo_filter(heard: str, spoken: str, echo: bool) -> None:
    assert is_probable_echo(heard, spoken) is echo


async def test_live_screen_serves_cache_only_while_screen_is_unchanged() -> None:
    win = FakeDesktop.make_window(0x200, "Planilha", "excel.exe", [el(1, "Salvar"), el(2, "Total", "Edit")])
    desk = FakeDesktop([win])
    observer = Observer(desk, VisionSettings(), vision_model=False)

    async def on_thread(fn):  # type: ignore[no-untyped-def]
        return fn()

    live = LiveScreen(observer, on_thread, interval_s=0.02, min_refresh_s=0.0)
    token = CancelToken()
    task = asyncio.create_task(live.run(token))
    try:
        for _ in range(50):
            if live.refreshes:
                break
            await asyncio.sleep(0.02)
        assert live.refreshes >= 1
        obs = await live.take()
        assert obs is not None and "Salvar" in obs.text
        # Another observation (e.g. by the agent) re-numbers the elements: the cache is stale.
        observer.observe(detail="elements")
        live.busy = lambda: True  # stop the loop from refreshing again
        assert await live.take() is None
    finally:
        token.cancel()
        await task
    assert live.hits == 1 and live.misses == 1


async def test_prefetch_while_busy_does_nothing() -> None:
    desk = FakeDesktop([FakeDesktop.make_window(0x300, "X", "x.exe", [el(1, "A")])])
    observer = Observer(desk, VisionSettings(), vision_model=False)

    async def on_thread(fn):  # type: ignore[no-untyped-def]
        return fn()

    live = LiveScreen(observer, on_thread, busy=lambda: True)
    live.prefetch()
    assert not live.refreshing and observer.observations == 0


def test_instant_command_skips_the_model(make_session) -> None:  # type: ignore[no-untyped-def]
    chat = ScriptedChat([])
    s = make_session(chat)
    assert s.loop is not None
    before = len(user_texts(chat))
    asyncio.run_coroutine_threadsafe(
        s.handle_request("minimiza o documentos", source="voice"), s.loop
    ).result(10)
    deadline = time.monotonic() + 5
    while (not s.turns) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert s.turns and s.turns[-1].actions == 1
    assert len(user_texts(chat)) == before  # the model was never asked
    assert s._desktop.windows[0].info.minimized  # type: ignore[union-attr]


def test_failed_instant_command_falls_back_to_the_model(make_session) -> None:  # type: ignore[no-untyped-def]
    chat = ScriptedChat([reply("Não encontrei esse app.")])
    s = make_session(chat)
    assert s.loop is not None
    asyncio.run_coroutine_threadsafe(s.handle_request("abre o teste um", source="voice"), s.loop).result(10)
    deadline = time.monotonic() + 5
    while (not s.turns) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert user_texts(chat)[-1].startswith("abre o teste um")


def test_silent_mode_by_voice(make_session) -> None:  # type: ignore[no-untyped-def]
    s = make_session(ScriptedChat([]))
    assert s.loop is not None
    assert s.config.speak_replies is False  # silent by default
    asyncio.run_coroutine_threadsafe(s.handle_request("pode falar", source="voice"), s.loop).result(10)
    assert s.config.speak_replies is True
    asyncio.run_coroutine_threadsafe(s.handle_request("fica em silêncio", source="voice"), s.loop).result(10)
    assert s.config.speak_replies is False
