"""Local speech-to-text with faster-whisper (CTranslate2).

Device "auto" tries CUDA (float16) and validates it with a warm-up decode,
because missing cuBLAS/cuDNN DLLs on Windows only fail at inference time;
on any failure it falls back to CPU int8.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from pathlib import Path

import numpy as np

from wingover.audio.resample import int16_to_float32, resample
from wingover.core.config import data_dir
from wingover.providers.base import AudioClip, SpeechToText, Transcript

log = logging.getLogger(__name__)

_dll_dirs_added = False
# A failed CUDA attempt can leave CTranslate2 in a state where a second CUDA
# attempt in the same process hangs or aborts; remember failures process-wide.
_cuda_failed = False
_CUDA_DLLS = ("cublas64_12.dll",)  # cuDNN ships inside the ctranslate2 wheel


def _add_nvidia_dll_dirs() -> None:
    """Make pip-installed NVIDIA runtime DLLs (``wingover[gpu]``) visible to CTranslate2.

    Only folders inside the installed ``nvidia`` package are added; nothing is changed system-wide.
    """
    global _dll_dirs_added
    if _dll_dirs_added or os.name != "nt":
        return
    _dll_dirs_added = True
    try:
        import nvidia  # type: ignore[import-not-found]
    except ImportError:
        return
    for base in getattr(nvidia, "__path__", []):
        for bin_dir in Path(base).glob("*/bin"):
            try:
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            except OSError:
                continue


def cuda_usable() -> bool:
    """True if a CUDA GPU is visible *and* the CUDA runtime DLLs CTranslate2 needs can load.

    Checking the DLLs up front avoids CTranslate2's late "cublas64_12.dll is not
    found" failure, which happens only at inference time.
    """
    if _cuda_failed:
        return False
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            return False
    except Exception:
        return False
    if os.name == "nt":
        import ctypes

        for dll in _CUDA_DLLS:
            try:
                ctypes.WinDLL(dll)
            except OSError:
                log.info("CUDA runtime %s not loadable; using CPU for faster-whisper", dll)
                return False
    return True


def whisper_language(language: str) -> str | None:
    if not language or language.lower() == "auto":
        return None
    return language.split("-")[0].lower()


class FasterWhisperSTT(SpeechToText):
    name = "faster-whisper"

    def __init__(
        self,
        model_size: str = "small",
        device: str = "auto",
        compute_type: str = "auto",
        download_root: str | Path | None = None,
        beam_size: int = 1,
        cpu_threads: int = 0,
    ) -> None:
        self.model_size = model_size
        self.device_pref = device
        self.compute_type_pref = compute_type
        self.download_root = (
            Path(download_root) if download_root else data_dir() / "models" / "faster-whisper"
        )
        self.beam_size = beam_size
        self.cpu_threads = cpu_threads or max(1, min(8, (os.cpu_count() or 4) // 2))
        self._model = None
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self.device = ""
        self.compute_type = ""
        self.load_ms = 0.0

    @classmethod
    def from_spec(cls, spec: str) -> FasterWhisperSTT:
        """``"local:faster-whisper:<size>"``, e.g. ``local:faster-whisper:small``."""
        parts = spec.split(":")
        size = parts[2] if len(parts) >= 3 and parts[2] else "small"
        return cls(model_size=size)

    def _candidates(self) -> list[tuple[str, str]]:
        if self.device_pref != "auto":
            ct = (
                self.compute_type_pref
                if self.compute_type_pref != "auto"
                else ("float16" if self.device_pref == "cuda" else "int8")
            )
            return [(self.device_pref, ct)]
        out = []
        _add_nvidia_dll_dirs()
        if cuda_usable():
            out.append(("cuda", "float16"))
        out.append(("cpu", "int8"))
        return out

    def load(self) -> None:
        """Load (and validate) the model. Blocking; call from a worker thread."""
        if self._model is not None:
            return
        with self._load_lock:  # warm-up and the first utterance may race
            if self._model is None:
                self._load()

    def _model_source(self) -> str:
        """Local model folder when already downloaded (no network check), else the model name."""
        try:
            from faster_whisper.utils import download_model

            path = download_model(self.model_size, local_files_only=True, cache_dir=str(self.download_root))
            return str(path)
        except Exception:
            return self.model_size

    def _load(self) -> None:
        from faster_whisper import WhisperModel

        _add_nvidia_dll_dirs()
        self.download_root.mkdir(parents=True, exist_ok=True)
        last_exc: Exception | None = None
        source = self._model_source()
        for device, compute in self._candidates():
            t0 = time.perf_counter()
            try:
                model = WhisperModel(
                    source,
                    device=device,
                    compute_type=compute,
                    download_root=str(self.download_root),
                    cpu_threads=self.cpu_threads,
                )
                # validation decode: CUDA library problems surface here
                segs, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="pt", beam_size=1)
                list(segs)
            except Exception as exc:
                log.info("faster-whisper on %s/%s unavailable: %s", device, compute, exc)
                if device == "cuda":
                    global _cuda_failed
                    _cuda_failed = True
                last_exc = exc
                continue
            self._model, self.device, self.compute_type = model, device, compute
            self.load_ms = (time.perf_counter() - t0) * 1000.0
            log.info(
                "faster-whisper %s loaded on %s (%s) in %.0f ms",
                self.model_size,
                device,
                compute,
                self.load_ms,
            )
            return
        raise RuntimeError(f"could not load faster-whisper: {last_exc}")

    async def warmup(self) -> None:
        await asyncio.to_thread(self.load)

    def transcribe_sync(self, clip: AudioClip, language: str = "pt-BR") -> Transcript:
        self.load()
        pcm = clip.pcm if clip.sample_rate == 16000 else resample(clip.pcm, clip.sample_rate, 16000)
        audio = int16_to_float32(pcm) if pcm.dtype == np.int16 else pcm.astype(np.float32)
        t0 = time.perf_counter()
        with self._lock:
            segments, info = self._model.transcribe(  # type: ignore[union-attr]
                audio,
                language=whisper_language(language),
                beam_size=self.beam_size,
                vad_filter=False,
                condition_on_previous_text=False,
                without_timestamps=True,
            )
            text = " ".join(s.text.strip() for s in segments).strip()
        return Transcript(
            text=text,
            language=info.language,
            duration_s=len(audio) / 16000.0,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )

    async def transcribe(self, clip: AudioClip, language: str = "pt-BR") -> Transcript:
        return await asyncio.to_thread(self.transcribe_sync, clip, language)
