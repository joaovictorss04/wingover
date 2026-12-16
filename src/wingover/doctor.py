"""`wingover doctor`: plain-language environment diagnostics (never prints secrets)."""

from __future__ import annotations

import platform
import sys
import time
from collections.abc import Callable

from wingover.core.config import AppConfig, data_dir


def _check(name: str, fn: Callable[[], str]) -> bool:
    t0 = time.perf_counter()
    try:
        detail = fn()
        print(f"  [ok]   {name}: {detail} ({(time.perf_counter() - t0) * 1000:.0f} ms)")
        return True
    except Exception as exc:
        print(f"  [FAIL] {name}: {type(exc).__name__}: {exc}")
        return False


def run_doctor(cfg: AppConfig) -> int:
    print(
        f"Wingover doctor — Python {sys.version.split()[0]}, "
        f"Windows {platform.release()} ({platform.version()})"
    )
    results: list[bool] = []

    def audio() -> str:
        import sounddevice as sd

        devs = sd.query_devices()
        ins = sum(1 for d in devs if d["max_input_channels"] > 0)
        outs = sum(1 for d in devs if d["max_output_channels"] > 0)
        return f"{ins} input / {outs} output endpoints"

    def voices() -> str:
        from wingover.providers.windows_tts import WindowsTTS

        v = WindowsTTS(language=cfg.language).voices()
        return ", ".join(v) or "no voices"

    def ocr() -> str:
        from winrt.windows.media.ocr import OcrEngine

        langs = [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
        if not any(t.lower().startswith(cfg.language.split("-")[0].lower()) for t in langs):
            raise RuntimeError(f"no OCR pack for {cfg.language} (installed: {langs})")
        return ", ".join(langs)

    def uia() -> str:
        from wingover.platform.windows.backend import WindowsDesktop

        d = WindowsDesktop()
        fg = d.foreground_window()
        els = d.snapshot(fg.hwnd if fg else None, max_elements=200)
        return f"{len(els)} elements in the foreground window ({fg.process_name if fg else '-'})"

    def capture() -> str:
        from wingover.platform.windows.backend import WindowsDesktop

        d = WindowsDesktop()
        cap = d.capture_monitor(1)
        size = f"{cap.image.width}x{cap.image.height}"
        return f"monitor 1 {size} in {cap.duration_ms:.0f} ms; {len(d.monitors())} monitor(s)"

    def vad() -> str:
        from wingover.audio.vad import SILERO_FILENAME, default_model_dir

        p = default_model_dir() / SILERO_FILENAME
        if not p.exists():
            raise FileNotFoundError("Silero VAD model missing — run: python scripts/fetch_models.py")
        return f"{p.stat().st_size // 1024} KB"

    def models() -> str:
        out = []
        r = cfg.roles
        for role in ("tools", "conversation", "vision", "reasoning", "realtime"):
            ref = getattr(r, role)
            if ref is None:
                continue
            prof = cfg.profile(ref.profile)
            if prof.is_local:
                import httpx

                try:
                    httpx.get(prof.resolved_base_url + "/models", timeout=1.5)
                    status = "server reachable"
                except Exception:
                    status = "local server NOT reachable"
            else:
                from wingover.security.secrets import has_api_key

                status = (
                    "key present" if has_api_key(prof) else "NO API KEY (wingover keys set " + prof.name + ")"
                )
            out.append(f"{role}={ref.profile}:{ref.model} [{status}]")
        out.append(f"stt={r.transcription}; tts={r.tts}")
        return "; ".join(out) if out else "no roles configured — run: wingover config init --mode hybrid"

    for name, fn in (
        ("audio devices", audio),
        ("speech voices", voices),
        ("OCR", ocr),
        ("UI Automation", uia),
        ("screen capture", capture),
        ("VAD model", vad),
        ("models", models),
    ):
        results.append(_check(name, fn))
    print(f"  data folder: {data_dir()}; config: {AppConfig.path()}")
    print(
        f"  security: confirm at {cfg.security.confirm_at}, block at {cfg.security.block_at}, "
        f"allowed folders: {len(cfg.security.allowed_dirs)}, telemetry: off"
    )
    return 0 if all(results) else 1
