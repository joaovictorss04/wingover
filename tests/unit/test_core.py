from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path

import pytest

from wingover.core.cancellation import Cancelled, CancelToken
from wingover.core.config import AppConfig, Mode
from wingover.core.events import Event, EventBus, StateChanged
from wingover.core.state import AssistantState, StateMachine
from wingover.memory.conversation import ConversationMemory


def test_event_bus_dispatch_by_type_and_base() -> None:
    bus = EventBus()
    specific, everything = [], []
    bus.subscribe(StateChanged, specific.append)
    unsub = bus.subscribe(Event, everything.append)
    bus.publish(StateChanged(old="idle", new="listening"))
    unsub()
    bus.publish(StateChanged(old="listening", new="idle"))
    assert len(specific) == 2 and len(everything) == 1
    assert specific[0].to_dict()["type"] == "StateChanged"


def test_handler_errors_do_not_propagate() -> None:
    bus = EventBus()
    bus.subscribe(StateChanged, lambda e: 1 / 0)
    bus.publish(StateChanged(old="a", new="b"))  # must not raise


def test_state_machine_all_states_and_pause() -> None:
    bus = EventBus()
    sm = StateMachine(bus)
    seen: list[str] = []
    bus.subscribe(StateChanged, lambda e: seen.append(e.new))
    for s in AssistantState:
        if s is not AssistantState.PAUSED:
            sm.set(s)
    sm.set(AssistantState.EXECUTING)
    sm.pause()
    assert sm.state == AssistantState.PAUSED
    assert sm.set(AssistantState.SPEAKING) is False  # sticky while paused
    sm.resume()
    assert sm.state == AssistantState.IDLE  # busy work is not resumed
    assert {s.value for s in AssistantState} <= set(seen)


def test_cancel_tree_and_latency() -> None:
    root = CancelToken()
    child = root.child()
    grandchild = child.child()
    fired: list[float] = []
    grandchild.on_cancel(lambda _r: fired.append(time.perf_counter()))
    t0 = time.perf_counter()
    root.cancel("emergency")
    assert grandchild.cancelled and grandchild.reason == "emergency"
    assert (fired[0] - t0) * 1000 < 50
    late = root.child()
    assert late.cancelled


def test_cancel_interrupts_thread_sleep() -> None:
    tok = CancelToken()
    threading.Timer(0.05, tok.cancel).start()
    t0 = time.perf_counter()
    with pytest.raises(Cancelled):
        tok.sleep(5)
    assert time.perf_counter() - t0 < 0.5


async def test_cancel_aborts_coroutine_quickly() -> None:
    tok = CancelToken()

    async def slow() -> int:
        await asyncio.sleep(10)
        return 1

    loop = asyncio.get_running_loop()
    loop.call_later(0.05, tok.cancel, "user")
    t0 = time.perf_counter()
    with pytest.raises(Cancelled):
        await tok.run(slow())
    assert (time.perf_counter() - t0) < 0.3


def test_config_roundtrip(tmp_path: Path) -> None:
    cfg = AppConfig()
    cfg.mode = Mode.LOCAL
    cfg.security.allowed_dirs = [str(tmp_path)]
    path = cfg.save(tmp_path / "config.toml")
    loaded = AppConfig.load(path)
    assert loaded.mode == Mode.LOCAL and loaded.security.allowed_dirs == [str(tmp_path)]
    assert loaded.security.telemetry is False and loaded.security.keep_history is False
    assert "api_key" not in path.read_text(encoding="utf-8")


def test_memory_budget_and_persistence_redacts(tmp_path: Path) -> None:
    mem = ConversationMemory(max_turns=3, persist_path=tmp_path / "h.db")
    for i in range(5):
        mem.add(f"pedido {i} email a{i}@example.com", f"resposta {i}")
    msgs = mem.messages()
    assert len(msgs) == 6 and msgs[-1].plain_text == "resposta 4"
    import sqlite3

    rows = sqlite3.connect(tmp_path / "h.db").execute("select user from turns").fetchall()
    mem.close()
    assert rows and all("@example.com" not in r[0] for r in rows)
