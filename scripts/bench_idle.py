"""Measure the real app at idle: overlay + tray + microphone + VAD + local STT loaded.

Safety: the AI model is deliberately NOT connected, so nothing heard by the
microphone can trigger actions on the desktop. Audio stays in memory.

    python scripts/bench_idle.py [--seconds 20] [--no-voice]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import threading
import time

import psutil


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--warmup", type=float, default=8.0)
    ap.add_argument("--no-voice", action="store_true")
    args = ap.parse_args()

    import wingover.providers.factory as factory

    def no_model(*_a: object, **_k: object) -> None:
        raise RuntimeError("benchmark: AI model intentionally disabled")

    factory.build_chat = no_model  # type: ignore[assignment]

    from PySide6.QtCore import QMetaObject, Qt

    from wingover.core.config import AppConfig
    from wingover.orchestrator.session import Session
    from wingover.ui.app import WingoverUi, ensure_app

    cfg = AppConfig.load()
    app = ensure_app()
    t0 = time.perf_counter()
    session = Session(cfg, voice=not args.no_voice, hotkeys=True)
    ui = WingoverUi(session.bus, cfg, session, apply_autostart=False)
    session.start(timeout=120)
    ui.show()
    startup_s = time.perf_counter() - t0
    proc = psutil.Process(os.getpid())
    samples: list[float] = []
    rss: list[int] = []
    result: dict[str, object] = {}

    def sampler() -> None:
        time.sleep(args.warmup)
        proc.cpu_percent(None)
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            time.sleep(1.0)
            samples.append(proc.cpu_percent(None) / psutil.cpu_count())
            rss.append(proc.memory_info().rss)
        # emergency stop latency (nothing running: measures the stop path itself)
        stops = []
        for _ in range(20):
            session.emergency_stop("benchmark")
            stops.append(session.last_stop_ms or 0.0)
        result.update(
            startup_s=round(startup_s, 2),
            voice=not args.no_voice,
            stt_device=getattr(session._stt, "device", None),
            cpu_percent_of_machine_mean=round(statistics.mean(samples), 2),
            cpu_percent_of_machine_max=round(max(samples), 2),
            rss_mb_mean=round(statistics.mean(rss) / 2**20, 1),
            rss_mb_max=round(max(rss) / 2**20, 1),
            emergency_stop_ms_p50=round(statistics.median(stops), 3),
            emergency_stop_ms_max=round(max(stops), 3),
            logical_cpus=psutil.cpu_count(),
        )
        QMetaObject.invokeMethod(app, "quit", Qt.ConnectionType.QueuedConnection)

    threading.Thread(target=sampler, daemon=True).start()
    app.exec()
    ui.shutdown()
    session.stop()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
