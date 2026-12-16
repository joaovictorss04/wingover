"""Local text-to-speech with the voices built into Windows.

Uses WinRT ``Windows.Media.SpeechSynthesis`` (the OneCore voices, e.g.
"Microsoft Maria" / "Microsoft Daniel" for pt-BR). Free, offline, no key.
"""

from __future__ import annotations

import asyncio
import logging

from wingover.audio.stream import load_wav
from wingover.providers.base import AudioClip, TextToSpeech

log = logging.getLogger(__name__)


def _winrt():
    from winrt.windows.media.speechsynthesis import SpeechSynthesizer
    from winrt.windows.storage.streams import DataReader

    return SpeechSynthesizer, DataReader


class WindowsTTS(TextToSpeech):
    name = "windows"

    def __init__(
        self,
        voice: str | None = None,
        language: str = "pt-BR",
        rate: float = 1.0,
        pitch: float = 1.0,
        volume: float = 1.0,
    ) -> None:
        self.voice = None if voice in (None, "", "auto") else voice
        self.language = language
        self.rate, self.pitch, self.volume = rate, pitch, volume
        self._synth = None
        self._voice_key: tuple[str | None, str] | None = None
        self._lock = asyncio.Lock()

    @classmethod
    def from_spec(cls, spec: str, language: str = "pt-BR") -> WindowsTTS:
        """``"windows:auto"`` or ``"windows:<voice name substring>"``."""
        _, _, voice = spec.partition(":")
        return cls(voice=voice or None, language=language)

    def voices(self) -> list[str]:
        synth_cls, _ = _winrt()
        return [f"{v.display_name} ({v.language})" for v in synth_cls.all_voices]

    def _pick_voice(self, voice: str | None, language: str):
        synth_cls, _ = _winrt()
        all_voices = list(synth_cls.all_voices)
        if voice:
            for v in all_voices:
                if voice.lower() in v.display_name.lower():
                    return v
            log.warning("voice %r not found; choosing by language", voice)
        lang = language.lower()
        for v in all_voices:
            if v.language.lower() == lang:
                return v
        prefix = lang.split("-")[0]
        for v in all_voices:
            if v.language.lower().startswith(prefix):
                return v
        return synth_cls.default_voice

    def _synthesizer(self, voice: str | None, language: str):
        synth_cls, _ = _winrt()
        key = (voice or self.voice, language)
        if self._synth is None:
            self._synth = synth_cls()
            opts = self._synth.options
            opts.speaking_rate = self.rate
            opts.audio_pitch = self.pitch
            opts.audio_volume = self.volume
        if key != self._voice_key:
            self._synth.voice = self._pick_voice(key[0], language)
            self._voice_key = key
        return self._synth

    async def synthesize(
        self, text: str, *, voice: str | None = None, language: str | None = None
    ) -> AudioClip:
        _, data_reader = _winrt()
        async with self._lock:
            synth = self._synthesizer(voice, language or self.language)
            stream = await synth.synthesize_text_to_stream_async(text)
            size = int(stream.size)
            reader = data_reader(stream.get_input_stream_at(0))
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
        pcm, rate = load_wav(bytes(buf))
        return AudioClip(pcm=pcm, sample_rate=rate)
