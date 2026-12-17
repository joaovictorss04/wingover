"""Command-line entry point.

wingover                 start the desktop app (overlay + tray + voice)
wingover doctor          check audio, voices, OCR, UI Automation, capture, models and keys
wingover run "pedido"    run one request as text (no voice), printing every action
wingover observe         print what the agent would see in the foreground window
wingover say "texto"     speak a sentence with the configured voice
wingover config path|show|init [--mode local|hybrid|cloud]
wingover keys set <profile> | delete <profile>
"""

from __future__ import annotations

import argparse
import getpass
import json
import time

from wingover import __version__
from wingover.core.config import AppConfig, Mode


def _cfg(args: argparse.Namespace) -> AppConfig:
    return AppConfig.load()


def cmd_gui(args: argparse.Namespace) -> int:
    from wingover.core.logging import setup_logging

    cfg = _cfg(args)
    setup_logging(retention_days=cfg.security.log_retention_days)
    from PySide6.QtCore import QMetaObject, Qt

    from wingover.orchestrator.session import Session
    from wingover.ui.app import WingoverUi, ensure_app

    app = ensure_app()
    if args.minimized:
        cfg.ui.start_minimized = True
    session = Session(cfg, voice=not args.no_voice)
    ui = WingoverUi(session.bus, cfg, session)
    # hotkey callbacks arrive on the hotkey thread: hop to the Qt thread
    session.on_show_hide = lambda: QMetaObject.invokeMethod(
        ui, "toggle_visibility", Qt.ConnectionType.QueuedConnection
    )
    session.on_quit = lambda: QMetaObject.invokeMethod(app, "quit", Qt.ConnectionType.QueuedConnection)
    session.start()
    ui.show()
    _quit_on_console_signals(app)
    code = app.exec()
    ui.shutdown()
    session.stop()
    return int(code)


def _quit_on_console_signals(app: object) -> None:
    """Make Ctrl+C / Ctrl+Break in the console close the app cleanly.

    Qt's event loop does not return to Python on its own, so a light timer lets the signal handler run.
    """
    import signal

    from PySide6.QtCore import QTimer

    def _quit(*_: object) -> None:
        app.quit()  # type: ignore[attr-defined]

    for name in ("SIGINT", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _quit)
    tick = QTimer(app)  # type: ignore[arg-type]
    tick.timeout.connect(lambda: None)
    tick.start(250)


def cmd_run(args: argparse.Namespace) -> int:
    from wingover.core.events import (
        ActionFinished,
        ActionStarted,
        ApprovalRequested,
        InjectionSuspected,
        Notice,
        StateChanged,
        TranscriptDelta,
        UsageUpdate,
    )
    from wingover.orchestrator.session import Session

    cfg = _cfg(args)
    session = Session(cfg, voice=args.speak, hotkeys=True)
    bus = session.bus
    bus.subscribe(ActionStarted, lambda e: print(f"  → [{e.risk}] {e.summary}", flush=True))
    bus.subscribe(
        ActionFinished,
        lambda e: print(
            f"    {'ok' if e.ok else 'FAILED'}{'' if e.verified is None else (' ✓' if e.verified else ' ✗')} "
            f"({e.duration_ms:.0f} ms) {e.message}",
            flush=True,
        ),
    )
    bus.subscribe(TranscriptDelta, lambda e: e.final and e.role == "assistant" and print(f"\n{e.text}\n"))
    bus.subscribe(Notice, lambda e: print(f"  ! {e.text}"))
    bus.subscribe(
        InjectionSuspected, lambda e: print(f"  ! possible prompt injection in {e.source}: {e.excerpt}")
    )
    bus.subscribe(StateChanged, lambda e: args.verbose and print(f"  [{e.new}] {e.detail}"))
    bus.subscribe(
        UsageUpdate,
        lambda e: (
            args.verbose
            and print(f"  usage: {e.input_tokens} in / {e.output_tokens} out, US$ {e.cost_usd:.5f}")
        ),
    )

    def ask(e: ApprovalRequested) -> None:
        reasons = "; ".join(e.reasons)
        answer = input(f"  ? APPROVE [{e.risk}] {e.summary} ({reasons}) [y/N] ").strip().lower()
        session.approve(e.request_id, answer in {"y", "s", "yes", "sim"})

    bus.subscribe(ApprovalRequested, ask)
    session.start()
    t0 = time.perf_counter()
    try:
        result = session.run_text(args.request)
    finally:
        session.stop()
    if result is not None:
        print(
            f"[{result.steps} model calls, {result.actions} actions, {time.perf_counter() - t0:.1f}s, "
            f"{result.usage.input_tokens}+{result.usage.output_tokens} tokens, US$ {result.cost_usd:.4f}]"
        )
    return 0 if result and not result.error else 1


def cmd_observe(args: argparse.Namespace) -> int:
    from wingover.platform.windows.backend import WindowsDesktop
    from wingover.vision.observation import Observer

    cfg = _cfg(args)
    if args.delay:
        time.sleep(args.delay)
    obs = Observer(WindowsDesktop(), cfg.vision, vision_model=True).observe(detail=args.detail)
    print(obs.text)
    print(f"\n[timings ms: {json.dumps({k: round(v, 1) for k, v in obs.timings_ms.items()})}]")
    if args.save_image and obs.image:
        with open(args.save_image, "wb") as fh:
            fh.write(obs.image.data)
        print(f"[screenshot saved: {args.save_image}]")
    return 0


def cmd_say(args: argparse.Namespace) -> int:
    import asyncio

    from wingover.audio.playback import Player
    from wingover.providers.factory import build_tts

    cfg = _cfg(args)

    async def main() -> None:
        tts = build_tts(cfg)
        t0 = time.perf_counter()
        clip = await tts.synthesize(args.text, language=cfg.language)
        print(f"synthesized {clip.duration_s:.2f}s of audio in {(time.perf_counter() - t0) * 1000:.0f} ms")
        player = Player(device=cfg.audio.output_device)
        player.start()
        player.play(clip)
        player.wait_done(timeout=clip.duration_s + 5)
        player.close()

    asyncio.run(main())
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from wingover.doctor import run_doctor

    return run_doctor(_cfg(args))


def cmd_config(args: argparse.Namespace) -> int:
    if args.action == "path":
        print(AppConfig.path())
    elif args.action == "show":
        print(json.dumps(_cfg(args).model_dump(mode="json"), indent=2, ensure_ascii=False))
    elif args.action == "init":
        from wingover.providers.defaults import default_roles

        cfg = _cfg(args)
        cfg.mode = Mode(args.mode)
        cfg.roles = default_roles(cfg.mode)
        print(f"saved {cfg.save()}")
    return 0


def cmd_keys(args: argparse.Namespace) -> int:
    from wingover.security.secrets import delete_api_key, set_api_key

    if args.action == "set":
        key = getpass.getpass(f"API key for profile '{args.profile}' (input hidden): ")
        if not key.strip():
            print("empty key, nothing saved")
            return 1
        set_api_key(args.profile, key)
        print("saved to Windows Credential Manager")
    else:
        delete_api_key(args.profile)
        print("deleted")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="wingover", description="Open-source voice + screen AI agent for Windows"
    )
    p.add_argument("--version", action="version", version=f"wingover {__version__}")
    sub = p.add_subparsers(dest="cmd")
    p.add_argument("--minimized", action="store_true", help="start hidden in the tray")
    p.add_argument("--no-voice", action="store_true", help="disable microphone and speech")
    g = sub.add_parser("gui", help="start the desktop app (default)")
    g.add_argument("--no-voice", action="store_true")
    g.add_argument("--minimized", action="store_true")
    r = sub.add_parser("run", help="run one request as text")
    r.add_argument("request")
    r.add_argument("--speak", action="store_true", help="also speak the replies")
    r.add_argument("-v", "--verbose", action="store_true")
    o = sub.add_parser("observe", help="print the observation of the foreground window")
    o.add_argument("--detail", default="auto", choices=["auto", "elements", "screenshot", "full"])
    o.add_argument("--delay", type=float, default=0.0, help="seconds to wait before observing")
    o.add_argument("--save-image")
    s = sub.add_parser("say", help="speak a sentence")
    s.add_argument("text")
    sub.add_parser("doctor", help="diagnose the environment")
    c = sub.add_parser("config", help="configuration file")
    c.add_argument("action", choices=["path", "show", "init"])
    c.add_argument("--mode", default="hybrid", choices=[m.value for m in Mode])
    k = sub.add_parser("keys", help="API keys in Windows Credential Manager")
    k.add_argument("action", choices=["set", "delete"])
    k.add_argument("profile")
    args = p.parse_args(argv)
    handlers = {
        "run": cmd_run,
        "observe": cmd_observe,
        "say": cmd_say,
        "doctor": cmd_doctor,
        "config": cmd_config,
        "keys": cmd_keys,
    }
    if args.cmd in (None, "gui"):
        return cmd_gui(args)
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
