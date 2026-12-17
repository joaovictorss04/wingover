"""Instant commands, speculative transcription, and the new confirmation rules."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from wingover.agents.fast_path import FastCommand, is_complete, match, plan
from wingover.audio.frontend import EARLY_END_SILENCE_MS, VoiceFrontend
from wingover.audio.stream import Frame
from wingover.audio.vad import Vad
from wingover.core.events import EventBus
from wingover.providers.base import AudioClip, SpeechToText, Transcript
from wingover.security.risk import ActionContext, Risk, assess


@pytest.mark.parametrize(
    ("text", "kind", "target"),
    [
        ("Abre o explorador de arquivos.", "open", "explorador de arquivos"),
        ("Pode abrir o WhatsApp, por favor?", "open", "whatsapp"),
        ("abra o google", "open", "google"),
        ("open notepad", "open", "notepad"),
        ("fecha as configurações do Windows", "close", "configura"),
        ("minimiza o chrome", "minimize", "chrome"),
        ("fecha essa janela", "close", "@foreground"),
        ("vai para downloads", "folder", "shell:Downloads"),
        ("abre a pasta downloads", "folder", "shell:Downloads"),
        ("vá para a área de trabalho", "folder", "shell:Desktop"),
    ],
)
def test_simple_commands_are_instant(text: str, kind: str, target: str) -> None:
    cmd = match(text)
    assert cmd is not None and (cmd.kind, cmd.target) == (kind, target)


@pytest.mark.parametrize(
    "text",
    [
        "abre o explorador e vai para downloads",  # two steps
        "abre isso",  # points at the screen
        "abra o arquivo teste 1",  # needs a search
        "que horas são",
        "abre o site do banco e paga a conta",
        "fecha tudo que estiver aberto agora mesmo por favor",
    ],
)
def test_everything_else_goes_to_the_model(text: str) -> None:
    assert match(text) is None


def test_early_end_only_for_unmistakable_targets() -> None:
    known = {"bloco de notas", "whatsapp"}.__contains__
    assert is_complete(FastCommand("open", "whatsapp"), known)
    assert not is_complete(FastCommand("open", "bloco"), known)  # maybe "bloco de notas" is coming
    assert not is_complete(FastCommand("open", "whatsapp"), None)
    assert is_complete(FastCommand("folder", "shell:Downloads"))
    assert is_complete(FastCommand("close", "@foreground"))


def test_folder_in_open_explorer_uses_the_address_bar() -> None:
    cmd = FastCommand("folder", "shell:Downloads", "downloads")
    assert plan(cmd, "explorer.exe") == [
        ("press_keys", {"keys": "ctrl+l"}),
        ("type_text", {"text": "shell:Downloads", "press_enter": True}),
    ]
    assert plan(cmd, "chrome.exe") == [("open_app", {"name": "shell:Downloads"})]


# -- confirmation rules ----------------------------------------------------------------------
@pytest.mark.parametrize("label", ["Desinstalar", "Install", "Excluir conta", "Redefinir", "Formatar"])
def test_destructive_buttons_need_a_yes(label: str) -> None:
    a = assess(
        "click_element", Risk.LOW, {"element_id": 3}, ActionContext("someapp.exe", "x", target_name=label)
    )
    assert a.risk is Risk.HIGH


def test_harmless_buttons_do_not_ask() -> None:
    a = assess(
        "click_element", Risk.LOW, {"element_id": 3}, ActionContext("someapp.exe", "x", target_name="Abrir")
    )
    assert a.risk < Risk.HIGH


def test_install_commands_need_a_yes() -> None:
    a = assess("type_text", Risk.LOW, {"text": "winget install foo"}, ActionContext("notepad.exe", "x"))
    assert a.risk >= Risk.HIGH
    a = assess("type_text", Risk.LOW, {"text": "pip install foo"}, ActionContext("powershell.exe", "x"))
    assert a.risk is Risk.CRITICAL


def test_windows_settings_can_be_closed_but_changes_ask() -> None:
    ctx = ActionContext("SystemSettings.exe", "Configurações")
    assert (
        assess("window_action", Risk.LOW, {"window": "Configurações", "action": "close"}, ctx).risk
        < Risk.HIGH
    )
    assert assess("click_element", Risk.LOW, {"element_id": 4}, ctx).risk is Risk.HIGH


def test_overwriting_a_file_asks() -> None:
    assert assess("write_file", Risk.MODERATE, {"path": "a.txt", "overwrite": True}).risk is Risk.HIGH


# -- speculative transcription -----------------------------------------------------------------
class ScriptVad(Vad):
    def __init__(self) -> None:
        self.p = 0.0

    def __call__(self, frame: np.ndarray) -> float:
        return self.p


class CountingSTT(SpeechToText):
    name = "fake"
    device = "cuda"

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    async def transcribe(self, clip: AudioClip, language: str = "") -> Transcript:
        self.calls += 1
        return Transcript(self.text, language)


async def _speak(fe: VoiceFrontend, vad: ScriptVad, speech_ms: int, silence_ms: int) -> int:
    """Feed speech then silence; return how many silent frames passed before an utterance arrived."""
    fm = fe.segmenter.frame_ms
    i = 0
    vad.p = 0.9
    for _ in range(int(speech_ms / fm)):
        await fe.process_frame(Frame(np.zeros(512, np.int16), i * fm / 1000, i))
        i += 1
    vad.p = 0.0
    for n in range(int(silence_ms / fm)):
        await fe.process_frame(Frame(np.zeros(512, np.int16), i * fm / 1000, i))
        i += 1
        for _ in range(3):
            await asyncio.sleep(0)
        if fe.got:  # type: ignore[attr-defined]
            return n + 1
    return -1


def _frontend(stt: CountingSTT, early: bool) -> tuple[VoiceFrontend, ScriptVad]:
    vad = ScriptVad()
    got: list[str] = []
    fe = VoiceFrontend(
        EventBus(),
        vad,
        stt,
        early_end=lambda t: early,
        speculative=True,
        on_utterance=lambda t, s: got.append(t),
    )
    fe.got = got  # type: ignore[attr-defined]
    return fe, vad


async def test_complete_command_ends_early_and_is_not_transcribed_twice() -> None:
    stt = CountingSTT("abre o whatsapp")
    fe, vad = _frontend(stt, early=True)
    frames = await _speak(fe, vad, 900, 1200)
    await fe.drain()
    assert fe.got == ["abre o whatsapp"]  # type: ignore[attr-defined]
    assert frames * fe.segmenter.frame_ms <= EARLY_END_SILENCE_MS + 3 * fe.segmenter.frame_ms
    assert fe.early_ends == 1 and fe.reused_transcripts == 1 and stt.calls == 1


async def test_other_speech_waits_for_the_pause_but_reuses_the_transcript() -> None:
    stt = CountingSTT("me explica o que tem nessa tela")
    fe, vad = _frontend(stt, early=False)
    frames = await _speak(fe, vad, 900, 1500)
    await fe.drain()
    assert fe.got == ["me explica o que tem nessa tela"]  # type: ignore[attr-defined]
    assert frames * fe.segmenter.frame_ms >= fe.segmenter.s.min_silence_ms
    assert fe.early_ends == 0 and fe.reused_transcripts == 1 and stt.calls == 1
