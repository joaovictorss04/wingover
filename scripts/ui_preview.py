"""Render every overlay state (dark + light) to PNG files for visual review.

Usage:  python scripts/ui_preview.py <output-dir>

Runs on Qt's offscreen platform; nothing is shown on screen and nothing is captured
from the desktop. Each PNG composites the translucent overlay over a neutral
backdrop so contrast can be judged.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":  # the offscreen platform has no font database of its own
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"))

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

from wingover.core import events as ev
from wingover.core.config import AppConfig
from wingover.core.events import EventBus
from wingover.ui.app import WingoverUi, _DemoController, ensure_app

STATES = [
    "idle",
    "listening",
    "thinking",
    "observing",
    "planning",
    "executing",
    "speaking",
    "waiting",
    "paused",
    "error",
]


def compose(widget, path: Path, dark: bool) -> None:
    pm = widget.grab()
    w, h = pm.width(), pm.height()
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w, h)
    if dark:
        g.setColorAt(0, QColor("#3B4A63"))
        g.setColorAt(1, QColor("#1F2937"))
    else:
        g.setColorAt(0, QColor("#DCE6F2"))
        g.setColorAt(1, QColor("#B9C7D8"))
    p.fillRect(QRect(0, 0, w, h), g)
    p.drawPixmap(QPoint(0, 0), pm)
    p.end()
    img.save(str(path))


def settle(app, seconds: float = 0.35) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = ensure_app()
    for theme_name in ("dark", "light"):
        cfg = AppConfig()
        cfg.ui.theme = theme_name
        cfg.language = "pt-BR"
        bus = EventBus()
        ui = WingoverUi(bus, cfg, _DemoController(), apply_autostart=False)
        o = ui.overlay
        o.show()
        prev = "idle"
        for i, s in enumerate(STATES):
            detail = {
                "executing": "Digitando 'Olá, mundo' no Bloco de Notas",
                "error": "Tempo esgotado na rede",
            }.get(s, "")
            bus.publish(ev.StateChanged(old=prev, new=s, detail=detail))
            prev = s
            if s == "observing":
                bus.publish(ev.CaptureActive(active=True, target="monitor 1"))
            if s in ("listening", "speaking"):
                for k in range(30):
                    bus.publish(
                        ev.AudioLevel(
                            source="mic" if s == "listening" else "speaker",
                            rms=0.03 + 0.12 * abs(((k * 7) % 11) / 11 - 0.5),
                        )
                    )
                    settle(app, 0.02)
            if s == "waiting":
                bus.publish(
                    ev.ApprovalRequested(
                        request_id="r1",
                        tool="delete_file",
                        summary="Excluir C:\\Projetos\\teste\\relatorio-antigo.txt",
                        risk="high",
                        reasons=("apaga um arquivo permanentemente", "pasta permitida: Projetos"),
                    )
                )
            if s == "listening":
                bus.publish(
                    ev.TranscriptDelta(
                        role="user",
                        text="Abra o Bloco de Notas e escreva um texto de teste",
                        final=True,
                        turn_id="u1",
                    )
                )
            settle(app)
            o.adjustSize()
            compose(o, out / f"{theme_name}-{i:02d}-{s}.png", theme_name == "dark")
            if s == "waiting":
                bus.publish(ev.ApprovalResolved(request_id="r1", approved=False))
            if s == "speaking":
                bus.publish(ev.CaptureActive(active=False))
        bus.publish(ev.StateChanged(old=prev, new="executing", detail="Digitando no Bloco de Notas"))
        # expanded panel
        bus.publish(
            ev.TranscriptDelta(
                role="assistant",
                text="Claro! Vou abrir o Bloco de Notas e digitar o texto.",
                final=True,
                turn_id="a1",
            )
        )
        bus.publish(ev.ActionStarted(action_id="x1", tool="open_app", summary="notepad", risk="low"))
        bus.publish(
            ev.ActionFinished(
                action_id="x1", tool="open_app", ok=True, verified=True, message="", duration_ms=612
            )
        )
        bus.publish(
            ev.ActionStarted(action_id="x2", tool="type_text", summary="'Olá, mundo'", risk="moderate")
        )
        bus.publish(
            ev.ActionFinished(
                action_id="x2",
                tool="type_text",
                ok=False,
                verified=False,
                message="foco mudou para outra janela",
                duration_ms=95,
            )
        )
        bus.publish(
            ev.UsageUpdate(
                provider="openai",
                model="gpt-demo",
                input_tokens=5321,
                output_tokens=402,
                images=3,
                cost_usd=0.0123,
            )
        )
        o.set_expanded(True, animate=False)
        settle(app)
        o.adjustSize()
        compose(o, out / f"{theme_name}-20-expanded-conversation.png", theme_name == "dark")
        o.tab_buttons[1].click()
        settle(app)
        compose(o, out / f"{theme_name}-21-expanded-actions.png", theme_name == "dark")
        o.tab_buttons[2].click()
        settle(app)
        compose(o, out / f"{theme_name}-22-expanded-usage.png", theme_name == "dark")
        dlg = ui.open_settings()
        settle(app)
        dlg.grab().save(str(out / f"{theme_name}-30-settings.png"))
        dlg.close()
        ui.shutdown()
    print(f"wrote previews to {out}")
    _ = Qt


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
