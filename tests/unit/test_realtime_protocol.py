"""Protocol test for the OpenAI Realtime client.

PROTOCOL TEST DOUBLE: a local ``websockets`` server on 127.0.0.1 speaks the
documented subset of the Realtime GA event protocol. It verifies what our
client sends and how it reacts; it is NOT a substitute for a live test against
the real API (that still needs an API key — see docs/protocols/openai-realtime.md).
"""

from __future__ import annotations

import asyncio
import base64
import json

import numpy as np
import pytest
from websockets.asyncio.server import serve

from wingover.providers.base import ImagePart, RealtimeHandlers, ToolCall, ToolSpec, Usage
from wingover.providers.openai_realtime import BYTES_PER_MS, OpenAIRealtimeSession

TOOLS = [ToolSpec("open_app", "Open an app", {"type": "object", "properties": {"name": {"type": "string"}}})]


class FakeRealtimeServer:
    def __init__(self) -> None:
        self.received: list[dict] = []
        self.headers: dict = {}
        self.path = ""
        self.ws = None
        self.got = asyncio.Condition()

    async def handler(self, ws) -> None:
        self.ws = ws
        self.headers = dict(ws.request.headers)
        self.path = ws.request.path
        await ws.send(json.dumps({"type": "session.created", "session": {"id": "sess_1"}}))
        async for raw in ws:
            ev = json.loads(raw)
            async with self.got:
                self.received.append(ev)
                self.got.notify_all()
            if ev["type"] == "session.update":
                await ws.send(json.dumps({"type": "session.updated", "session": ev["session"]}))

    async def wait_for(self, typ: str, count: int = 1, timeout: float = 3.0) -> list[dict]:
        async def cond() -> list[dict]:
            async with self.got:
                await self.got.wait_for(lambda: len([e for e in self.received if e["type"] == typ]) >= count)
                return [e for e in self.received if e["type"] == typ]

        return await asyncio.wait_for(cond(), timeout)

    async def emit(self, ev: dict) -> None:
        await self.ws.send(json.dumps(ev))


@pytest.fixture
async def server():
    fake = FakeRealtimeServer()
    async with serve(fake.handler, "127.0.0.1", 0) as srv:
        port = srv.sockets[0].getsockname()[1]
        yield fake, f"ws://127.0.0.1:{port}/v1/realtime"


async def test_realtime_session_protocol(server):
    fake, url = server
    audio_out: list[bytes] = []
    transcripts: list[tuple[str, str, bool]] = []
    usages: list[Usage] = []
    speech_started = asyncio.Event()
    tool_calls: list[ToolCall] = []

    async def on_tool(call: ToolCall) -> str:
        tool_calls.append(call)
        return json.dumps({"ok": True, "opened": call.arguments["name"]})

    handlers = RealtimeHandlers(
        on_audio=audio_out.append,
        on_transcript=lambda r, t, f: transcripts.append((r, t, f)),
        on_speech_started=speech_started.set,
        on_tool_call=on_tool,
        on_response_done=usages.append,
    )
    sess = OpenAIRealtimeSession("sk-test", "gpt-realtime-2.1-mini", url=url, voice="marin", language="pt")
    await sess.connect("Você é o Wingover.", TOOLS, handlers)
    assert await sess.wait_ready()

    # 1) handshake: auth header, model query param, GA session.update shape
    upd = (await fake.wait_for("session.update"))[0]["session"]
    assert fake.headers["authorization"] == "Bearer sk-test"
    assert "model=gpt-realtime-2.1-mini" in fake.path
    assert upd["type"] == "realtime" and upd["instructions"] == "Você é o Wingover."
    assert upd["audio"]["input"]["format"] == {"type": "audio/pcm", "rate": 24000}
    assert upd["audio"]["input"]["turn_detection"]["type"] == "semantic_vad"
    assert upd["audio"]["input"]["turn_detection"]["interrupt_response"] is True
    assert upd["audio"]["input"]["transcription"] == {"model": "gpt-transcribe", "language": "pt"}
    assert upd["audio"]["output"]["voice"] == "marin"
    assert upd["tools"][0] == {
        "type": "function",
        "name": "open_app",
        "description": "Open an app",
        "parameters": TOOLS[0].parameters,
    }

    # 2) audio append is base64 PCM16
    pcm = (np.sin(np.arange(480) / 5) * 1000).astype("<i2").tobytes()  # 20 ms at 24 kHz
    await sess.send_audio(pcm)
    app = (await fake.wait_for("input_audio_buffer.append"))[0]
    assert base64.b64decode(app["audio"]) == pcm

    # image item (no response.create)
    await sess.send_image(ImagePart(b"\xff\xd8jpg", detail="low"), note="tela atual")
    img = (await fake.wait_for("conversation.item.create"))[0]["item"]
    assert img["role"] == "user" and img["content"][1]["type"] == "input_image"
    assert img["content"][1]["image_url"].startswith("data:image/jpeg;base64,")

    # 3) tool call round trip
    await fake.emit({"type": "response.created", "response": {"id": "resp_1"}})
    await fake.emit(
        {
            "type": "response.function_call_arguments.done",
            "response_id": "resp_1",
            "item_id": "it_f",
            "call_id": "call_42",
            "name": "open_app",
            "arguments": '{"name": "notepad"}',
        }
    )
    await fake.emit(
        {
            "type": "response.done",
            "response": {
                "id": "resp_1",
                "status": "completed",
                "usage": {
                    "input_tokens": 300,
                    "output_tokens": 20,
                    "input_token_details": {"audio_tokens": 120, "cached_tokens": 100},
                    "output_token_details": {"audio_tokens": 0, "text_tokens": 20},
                },
            },
        }
    )
    outputs = await fake.wait_for("conversation.item.create", 2)
    fco = outputs[1]["item"]
    assert fco["type"] == "function_call_output" and fco["call_id"] == "call_42"
    assert json.loads(fco["output"]) == {"ok": True, "opened": "notepad"}
    await fake.wait_for("response.create")  # model is asked to continue after tool output
    assert tool_calls[0].arguments == {"name": "notepad"}
    assert usages[0].audio_input_tokens == 120 and usages[0].cached_input_tokens == 100

    # 4) assistant audio + transcript, then barge-in -> cancel + truncate
    await fake.emit({"type": "response.created", "response": {"id": "resp_2"}})
    chunk = b"\x00\x01" * (BYTES_PER_MS * 500 // 2)  # 500 ms of audio
    for _ in range(2):
        await fake.emit(
            {
                "type": "response.output_audio.delta",
                "response_id": "resp_2",
                "item_id": "it_a",
                "output_index": 0,
                "content_index": 0,
                "delta": base64.b64encode(chunk).decode(),
            }
        )
    await fake.emit(
        {"type": "response.output_audio_transcript.delta", "item_id": "it_a", "delta": "Abrindo o "}
    )
    await fake.emit(
        {
            "type": "conversation.item.input_audio_transcription.completed",
            "item_id": "it_u",
            "content_index": 0,
            "transcript": "pare",
        }
    )
    await fake.emit({"type": "input_audio_buffer.speech_started", "audio_start_ms": 1000, "item_id": "it_u2"})
    await asyncio.wait_for(speech_started.wait(), 2)
    assert sum(len(a) for a in audio_out) == 2 * len(chunk)
    assert sess.current_audio_ms == pytest.approx(1000)

    await sess.cancel_response(played_ms=640)
    await fake.wait_for("response.cancel")
    trunc = (await fake.wait_for("conversation.item.truncate"))[0]
    assert trunc == {
        "type": "conversation.item.truncate",
        "item_id": "it_a",
        "content_index": 0,
        "audio_end_ms": 640,
    }
    assert ("assistant", "Abrindo o ", False) in transcripts
    assert ("user", "pare", True) in transcripts

    # 5) beta event names are still understood
    await fake.emit(
        {"type": "response.audio.delta", "item_id": "it_b", "delta": base64.b64encode(b"\x00\x00").decode()}
    )
    await asyncio.sleep(0.05)
    assert audio_out[-1] == b"\x00\x00"

    await sess.close()


async def test_truncate_is_clamped_to_received_audio(server):
    fake, url = server
    sess = OpenAIRealtimeSession("sk-test", url=url, turn_detection="server_vad")
    await sess.connect("x", [], RealtimeHandlers())
    upd = (await fake.wait_for("session.update"))[0]["session"]
    td = upd["audio"]["input"]["turn_detection"]
    assert td["type"] == "server_vad" and td["silence_duration_ms"] == 500 and td["prefix_padding_ms"] == 300
    await fake.emit(
        {
            "type": "response.output_audio.delta",
            "item_id": "it_x",
            "delta": base64.b64encode(b"\x00" * BYTES_PER_MS * 100).decode(),
        }
    )
    await asyncio.sleep(0.05)
    await sess.cancel_response(played_ms=5_000)  # played more than received -> clamp to 100 ms
    trunc = (await fake.wait_for("conversation.item.truncate"))[0]
    assert trunc["audio_end_ms"] == 100
    await sess.close()
