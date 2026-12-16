"""Anthropic provider: message conversion and streaming parser (httpx.MockTransport, no network)."""

from __future__ import annotations

import json

import httpx

from wingover.providers.anthropic import AnthropicChat, build_anthropic_messages
from wingover.providers.base import ImagePart, Message, TextPart, ToolCall, ToolSpec

TOOLS = [
    ToolSpec("observe_screen", "Observe", {"type": "object", "properties": {}}),
    ToolSpec("type_text", "Type", {"type": "object", "properties": {"text": {"type": "string"}}}),
]


def conversation() -> list[Message]:
    return [
        Message.text("system", "You are Wingover."),
        Message.text("system", "Untrusted policy."),
        Message.text("user", "Abra o bloco de notas"),
        Message(
            role="assistant",
            content=[TextPart("Abrindo.")],
            tool_calls=[
                ToolCall("tu_1", "observe_screen", {}),
                ToolCall("tu_2", "type_text", {"text": "oi"}),
            ],
        ),
        Message(role="tool", content=[TextPart("screen ok")], tool_call_id="tu_1"),
        Message(role="tool", content=[TextPart("typed")], tool_call_id="tu_2"),
        Message(
            role="user", content=[TextPart("Screenshot after step:"), ImagePart(b"\x89PNG", mime="image/png")]
        ),
    ]


def test_message_conversion_merges_and_orders_blocks():
    turns, system = build_anthropic_messages(conversation())
    assert system == "You are Wingover.\n\nUntrusted policy."
    assert [t["role"] for t in turns] == ["user", "assistant", "user"]
    assistant = turns[1]["content"]
    assert assistant[0] == {"type": "text", "text": "Abrindo."}
    assert [b["type"] for b in assistant[1:]] == ["tool_use", "tool_use"]
    last = turns[2]["content"]
    assert [b["type"] for b in last] == ["tool_result", "tool_result", "text", "image"]
    assert last[0]["tool_use_id"] == "tu_1" and last[1]["content"] == "typed"
    assert last[3]["source"]["media_type"] == "image/png"


def test_conversation_must_start_with_user():
    turns, _ = build_anthropic_messages([Message.text("assistant", "Oi!"), Message.text("user", "olá")])
    assert turns[0]["role"] == "user"


async def test_streaming_parser_text_tool_use_and_cache_usage():
    seen: dict = {}
    events = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "model": "claude-sonnet-5-5",
                    "usage": {
                        "input_tokens": 50,
                        "cache_read_input_tokens": 900,
                        "cache_creation_input_tokens": 0,
                        "output_tokens": 1,
                    },
                },
            },
        ),
        (
            "content_block_start",
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        ),
        (
            "content_block_delta",
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Digitando"}},
        ),
        ("ping", {"type": "ping"}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        (
            "content_block_start",
            {
                "type": "content_block_start",
                "index": 1,
                "content_block": {"type": "tool_use", "id": "toolu_9", "name": "type_text", "input": {}},
            },
        ),
        (
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 1,
                "delta": {"type": "input_json_delta", "partial_json": '{"text": "ol'},
            },
        ),
        (
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 1,
                "delta": {"type": "input_json_delta", "partial_json": 'á"}'},
            },
        ),
        ("content_block_stop", {"type": "content_block_stop", "index": 1}),
        (
            "message_delta",
            {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 42}},
        ),
        ("message_stop", {"type": "message_stop"}),
    ]
    body = "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()

    def handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chat = AnthropicChat("claude-sonnet-5-5", "sk-ant-test", client=client)
    deltas: list[str] = []
    resp = await chat.chat(conversation(), TOOLS, on_text=deltas.append)

    assert resp.text == "Digitando" and deltas == ["Digitando"]
    assert resp.tool_calls[0].id == "toolu_9"
    assert resp.tool_calls[0].arguments == {"text": "olá"}
    assert resp.stop_reason == "tool_use"
    assert resp.usage.input_tokens == 950 and resp.usage.cached_input_tokens == 900
    assert resp.usage.output_tokens == 42 and resp.usage.image_count == 1

    h, b = seen["headers"], seen["body"]
    assert h["x-api-key"] == "sk-ant-test" and h["anthropic-version"]
    assert b["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert b["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in b["tools"][0]
    assert b["stream"] is True and b["max_tokens"] == 1024


async def test_non_streaming_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "claude-haiku-5-5",
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": "Pronto."}],
                "usage": {"input_tokens": 12, "output_tokens": 3},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    chat = AnthropicChat("claude-haiku-5-5", "k", client=client, stream=False)
    resp = await chat.chat([Message.text("user", "oi")])
    assert resp.text == "Pronto." and resp.tool_calls == [] and resp.usage.input_tokens == 12
