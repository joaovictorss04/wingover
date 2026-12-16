import asyncio

import numpy as np

from wingover.audio.speaker import Speaker, clean_for_speech, split_sentences
from wingover.core.events import EventBus, TranscriptDelta
from wingover.providers.base import AudioClip, TextToSpeech


def test_streaming_split_waits_for_whitespace() -> None:
    s, rest = split_sentences("Abri o Bloco de Notas. Agora vou digitar", min_chars=5)
    assert s == ["Abri o Bloco de Notas."]
    assert rest == "Agora vou digitar"
    s, rest = split_sentences("Terminei!", min_chars=5)
    assert s == [] and rest == "Terminei!"  # might continue ("Terminei!!" / "Terminei!?")
    s, rest = split_sentences("Terminei!", min_chars=5, final=True)
    assert s == ["Terminei!"] and rest == ""


def test_abbreviations_decimals_and_short_fragments() -> None:
    text = "O Sr. Silva pagou 3.5 mil reais, etc. e saiu. Ok. Depois disso, tudo certo? Sim! "
    s, rest = split_sentences(text, min_chars=12)
    assert s[0] == "O Sr. Silva pagou 3.5 mil reais, etc. e saiu."
    assert "Ok. Depois disso, tudo certo?" in s
    assert rest == "Sim! " or rest.strip() == "Sim!"
    s, _ = split_sentences(text, min_chars=12, final=True)
    assert s[-1].endswith("Sim!")


def test_newlines_and_ellipsis() -> None:
    s, _ = split_sentences("Primeiro passo concluído…\nSegundo passo em andamento; quase lá ", min_chars=5)
    assert s[0] == "Primeiro passo concluído…"
    assert s[1] == "Segundo passo em andamento;"


def test_clean_for_speech_strips_markdown() -> None:
    assert (
        clean_for_speech("**Pronto**: veja `config.toml` em [docs](https://x.y/z)")
        == "Pronto: veja config.toml em docs"
    )
    assert clean_for_speech("Acesse https://example.com agora") == "Acesse link agora"


class FakeTTS(TextToSpeech):
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def synthesize(self, text: str, *, voice: str | None = None, language: str = "pt-BR") -> AudioClip:
        self.calls.append(text)
        await asyncio.sleep(0.01)
        return AudioClip(np.zeros(160, np.int16), 16000)


class FakePlayer:
    def __init__(self) -> None:
        self.clips: list[AudioClip] = []
        self.interrupted = 0

    @property
    def is_playing(self) -> bool:
        return False

    def play(self, clip: AudioClip) -> None:
        self.clips.append(clip)

    def interrupt(self) -> None:
        self.interrupted += 1


async def test_speaker_streams_sentences_and_interrupts() -> None:
    bus = EventBus()
    deltas: list[TranscriptDelta] = []
    bus.subscribe(TranscriptDelta, deltas.append)
    tts, player = FakeTTS(), FakePlayer()
    sp = Speaker(tts, player, bus, min_chars=5)  # type: ignore[arg-type]
    await sp.start()
    for chunk in ["Vou abrir ", "o navegador. ", "Depois ", "pesquiso a previsão."]:
        sp.feed(chunk)
    sp.flush()
    await sp.wait_done()
    assert tts.calls == ["Vou abrir o navegador.", "Depois pesquiso a previsão."]
    assert len(player.clips) == 2
    assert deltas[-1].final and [d.text.strip() for d in deltas[:-1]] == tts.calls

    sp.feed("Uma frase longa que vai ser interrompida. Outra frase que nunca deve tocar. ")
    sp.interrupt()
    sp.flush()
    await sp.wait_done()
    await asyncio.sleep(0.05)
    assert player.interrupted == 1
    assert "Outra frase que nunca deve tocar." not in tts.calls
    await sp.close()
