"""OpenAI-compatible chat provider against httpx.MockTransport fixtures (no network)."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from wingover.core.cancellation import Cancelled, CancelToken
from wingover.providers.base import ImagePart, Message, TextPart, ToolCall, ToolSpec
from wingover.providers.http import backoff_delay, parse_sse_lines
from wingover.providers.openai_compat import OpenAICompatibleChat, parse_arguments

TOOLS = [
    ToolSpec(
        "click_element", "Click an element", {"type": "object", "properties": {"id": {"type": "integer"}}}
    )
]


def sse(*chunks: dict | str) -> bytes:
    out = []
    for c in chunks:
        out.append("data: " + (c if isinstance(c, str) else json.dumps(c)) + "\n\n")
    return "".join(out).encode()


def make(handler, **kw) -> OpenAICompatibleChat:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenAICompatibleChat("test-model", "https://api.example.test/v1", "sk-test", client=client, **kw)


def test_parse_sse_lines_multiline_and_comments():
    lines = [": keepalive", "event: x", "data: a", "data: b", "", "data: [DONE]", ""]
    evs = list(parse_sse_lines(lines))
    assert evs[0].event == "x" and evs[0].data == "a\nb"
    assert evs[1].data == "[DONE]"


def test_parse_arguments_tolerant():
    assert parse_arguments('{"id": 3}') == {"id": 3}
    assert parse_arguments('```json\n{"id": 4}\n```') == {"id": 4}
    assert parse_arguments("") == {}
    assert "_error" in parse_arguments("{not json")


def test_backoff_honours_retry_after():
    assert backoff_delay(0, "2") == 2.0
    assert 0 <= backoff_delay(3) <= 4.0


async def test_streaming_text_and_tool_calls_and_payload_shape():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        body = sse(
            {
                "model": "test-model",
                "choices": [{"index": 0, "delta": {"role": "assistant", "content": "Vou "}}],
            },
            {"choices": [{"index": 0, "delta": {"content": "clicar."}}]},
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {"name": "click_element", "arguments": ""},
                                }
                            ]
                        },
                    }
                ]
            },
            {
                "choices": [
                    {"index": 0, "delta": {"tool_calls": [{"index": 0, "function": {"arguments": '{"id":'}}]}}
                ]
            },
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {"tool_calls": [{"index": 0, "function": {"arguments": " 7}"}}]},
                        "finish_reason": "tool_calls",
                    }
                ]
            },
            {
                "choices": [],
                "usage": {
                    "prompt_tokens": 120,
                    "completion_tokens": 15,
                    "prompt_tokens_details": {"cached_tokens": 100},
                },
            },
            "[DONE]",
        )
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    chat = make(handler, provider_name="openai")
    deltas: list[str] = []
    img = ImagePart(b"\xff\xd8fakejpeg", detail="low")
    messages = [
        Message.text("system", "sys"),
        Message.text("user", "clique no botão"),
        Message(role="assistant", content=[], tool_calls=[ToolCall("c0", "observe_screen", {}, "{}")]),
        Message(role="tool", content=[TextPart("ok")], tool_call_id="c0", name="observe_screen"),
        Message(role="user", content=[TextPart("screenshot:"), img]),
    ]
    resp = await chat.chat(messages, TOOLS, on_text=deltas.append)

    assert resp.text == "Vou clicar."
    assert deltas == ["Vou ", "clicar."]
    assert len(resp.tool_calls) == 1
    tc = resp.tool_calls[0]
    assert (tc.id, tc.name, tc.arguments) == ("call_1", "click_element", {"id": 7})
    assert resp.usage.input_tokens == 120 and resp.usage.cached_input_tokens == 100
    assert resp.usage.image_count == 1
    assert resp.stop_reason == "tool_calls"
    assert resp.first_token_ms is not None

    body = seen["body"]
    assert seen["auth"] == "Bearer sk-test"
    assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
    assert "max_completion_tokens" in body  # OpenAI uses the newer field
    assert body["tools"][0]["function"]["name"] == "click_element"
    assistant = body["messages"][2]
    assert assistant["content"] is None and assistant["tool_calls"][0]["id"] == "c0"
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "c0", "content": "ok"}
    user_parts = body["messages"][4]["content"]
    assert user_parts[0] == {"type": "text", "text": "screenshot:"}
    assert user_parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert user_parts[1]["image_url"]["detail"] == "low"


async def test_non_streaming_and_local_server_max_tokens():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "model": "local",
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "t1",
                                    "type": "function",
                                    "function": {"name": "click_element", "arguments": {"id": 2}},
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chat = OpenAICompatibleChat(
        "qwen", "http://127.0.0.1:8080/v1", None, provider_name="llamacpp", stream=False, client=client
    )
    resp = await chat.chat([Message.text("user", "oi")], TOOLS)
    assert resp.tool_calls[0].arguments == {"id": 2}  # dict arguments (Ollama-style) accepted
    assert "max_tokens" in seen["body"] and "max_completion_tokens" not in seen["body"]
    assert seen["auth"] is None


async def test_downgrades_when_server_rejects_tools_and_images():
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if "tools" in body:
            return httpx.Response(400, json={"error": {"message": "this model does not support tools"}})
        if isinstance(body["messages"][0]["content"], list):
            return httpx.Response(400, json={"error": {"message": "image input not supported"}})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chat = OpenAICompatibleChat(
        "m", "http://127.0.0.1:1234/v1", provider_name="lmstudio", stream=False, client=client
    )
    msg = Message(role="user", content=[TextPart("veja"), ImagePart(b"x")])
    resp = await chat.chat([msg], TOOLS)
    assert resp.text == "ok"
    assert len(calls) == 3
    assert not chat.supports_tools and not chat.supports_vision
    assert "image(s) omitted" in calls[-1]["messages"][0]["content"]
    assert resp.usage.image_count == 0


async def test_retries_on_429_then_succeeds(monkeypatch):
    import wingover.providers.http as http_mod

    monkeypatch.setattr(http_mod, "backoff_delay", lambda *a, **k: 0.0)
    n = {"i": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        n["i"] += 1
        if n["i"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "rate"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "done"}}]})

    chat = make(handler, stream=False)
    resp = await chat.chat([Message.text("user", "x")])
    assert resp.text == "done" and n["i"] == 2


async def test_cancel_aborts_stream_quickly():
    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
            await asyncio.sleep(30)
            yield b"data: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=SlowStream(), headers={"content-type": "text/event-stream"})

    chat = make(handler)
    token = CancelToken()
    loop = asyncio.get_running_loop()
    loop.call_later(0.1, token.cancel, "user stop")
    t0 = loop.time()
    with pytest.raises(Cancelled):
        await token.run(chat.chat([Message.text("user", "x")], cancel=token))
    assert loop.time() - t0 < 1.0
