"""Anthropic Messages API provider (Claude) with streaming, tools, vision and
prompt caching.

Message-shape rules (see ``docs/protocols/chat-providers.md``):
* ``system`` messages are concatenated into the top-level ``system`` param.
* ``tool`` messages become ``tool_result`` blocks in a ``user`` turn placed right
  after the assistant ``tool_use`` turn; a following user message carrying
  screenshots is merged into that same turn (tool_result blocks first).
* Consecutive messages with the same role are merged (the API requires
  alternating user/assistant turns).
* The system prompt and the tool list are marked with ``cache_control`` so the
  stable prefix is cached across agent steps.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from wingover.core.cancellation import CancelToken
from wingover.providers.base import (
    ChatProvider,
    ChatResponse,
    ImagePart,
    Message,
    ProviderError,
    TextCallback,
    TextPart,
    ToolCall,
    ToolSpec,
    Usage,
    to_anthropic_tools,
)
from wingover.providers.http import make_client, post_json, stream_sse
from wingover.providers.openai_compat import count_images, parse_arguments

DEFAULT_BASE_URL = "https://api.anthropic.com/v1"
# Stable, long-supported version header. Newer dated versions exist; override via ``api_version``.
DEFAULT_API_VERSION = "2023-06-01"


def build_anthropic_messages(messages: list[Message]) -> tuple[list[dict[str, Any]], str]:
    """Convert neutral messages to (anthropic_messages, system_text)."""
    system_parts: list[str] = []
    turns: list[dict[str, Any]] = []

    def push(role: str, blocks: list[dict[str, Any]]) -> None:
        if not blocks:
            return
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"].extend(blocks)
        else:
            turns.append({"role": role, "content": list(blocks)})

    for m in messages:
        if m.role == "system":
            if m.plain_text:
                system_parts.append(m.plain_text)
            continue
        if m.role == "tool":
            push(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": m.tool_call_id or "",
                        "content": m.plain_text or "(no output)",
                    }
                ],
            )
            continue
        blocks: list[dict[str, Any]] = []
        for p in m.content:
            if isinstance(p, TextPart) and p.text:
                blocks.append({"type": "text", "text": p.text})
            elif isinstance(p, ImagePart) and m.role == "user":
                blocks.append(
                    {"type": "image", "source": {"type": "base64", "media_type": p.mime, "data": p.b64}}
                )
        if m.role == "assistant":
            for tc in m.tool_calls:
                blocks.append({"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.arguments or {}})
        push("user" if m.role == "user" else "assistant", blocks)

    # tool_result blocks must come first in their user turn.
    for t in turns:
        if t["role"] == "user":
            t["content"].sort(key=lambda b: 0 if b.get("type") == "tool_result" else 1)
    if turns and turns[0]["role"] != "user":
        turns.insert(0, {"role": "user", "content": [{"type": "text", "text": "(continue)"}]})
    return turns, "\n\n".join(system_parts)


class AnthropicChat(ChatProvider):
    provider_name = "anthropic"

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        api_version: str = DEFAULT_API_VERSION,
        timeout_s: float = 60.0,
        stream: bool = True,
        max_retries: int = 2,
        prompt_caching: bool = True,
        client: httpx.AsyncClient | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(model)
        if not api_key:
            raise ProviderError("Anthropic API key is missing")
        self.base_url = base_url.rstrip("/")
        self.stream = stream
        self.max_retries = max_retries
        self.prompt_caching = prompt_caching
        self._headers = {
            "x-api-key": api_key,
            "anthropic-version": api_version,
            "content-type": "application/json",
        }
        self._headers.update(extra_headers or {})
        self._client = client or make_client(timeout_s)
        self._owns_client = client is None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def build_payload(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        temperature: float | None,
        max_tokens: int,
        stream: bool,
    ) -> dict[str, Any]:
        turns, system = build_anthropic_messages(messages)
        payload: dict[str, Any] = {"model": self.model, "max_tokens": max_tokens, "messages": turns}
        if system:
            block: dict[str, Any] = {"type": "text", "text": system}
            if self.prompt_caching:
                block["cache_control"] = {"type": "ephemeral"}
            payload["system"] = [block]
        if tools:
            tool_defs = to_anthropic_tools(tools)
            if self.prompt_caching:
                tool_defs[-1] = {**tool_defs[-1], "cache_control": {"type": "ephemeral"}}
            payload["tools"] = tool_defs
        if temperature is not None:
            payload["temperature"] = temperature
        if stream:
            payload["stream"] = True
        return payload

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        temperature: float | None = None,
        max_tokens: int = 1024,
        cancel: CancelToken | None = None,
        on_text: TextCallback | None = None,
    ) -> ChatResponse:
        url = f"{self.base_url}/messages"
        payload = self.build_payload(messages, tools, temperature, max_tokens, self.stream)
        if self.stream:
            resp = await self._stream(url, payload, cancel, on_text)
        else:
            resp = await self._once(url, payload, cancel, on_text)
        resp.usage.image_count = count_images(messages)
        return resp

    @staticmethod
    def _usage(u: dict[str, Any] | None, base: Usage | None = None) -> Usage:
        usage = base or Usage()
        if not u:
            return usage
        cache_read = int(u.get("cache_read_input_tokens") or 0)
        cache_write = int(u.get("cache_creation_input_tokens") or 0)
        if "input_tokens" in u:
            # Anthropic's input_tokens excludes cached tokens; we report the full prompt size.
            usage.input_tokens = int(u.get("input_tokens") or 0) + cache_read + cache_write
            usage.cached_input_tokens = cache_read
        if "output_tokens" in u:
            usage.output_tokens = int(u.get("output_tokens") or 0)
        return usage

    async def _once(
        self, url: str, payload: dict[str, Any], cancel: CancelToken | None, on_text: TextCallback | None
    ) -> ChatResponse:
        t0 = time.perf_counter()
        data = await post_json(
            self._client, url, payload, self._headers, max_retries=self.max_retries, cancel=cancel
        )
        latency = (time.perf_counter() - t0) * 1000
        text, calls = "", []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text += block.get("text", "")
            elif block.get("type") == "tool_use":
                args = block.get("input") or {}
                calls.append(ToolCall(block.get("id", ""), block.get("name", ""), args, json.dumps(args)))
        if text and on_text:
            on_text(text)
        return ChatResponse(
            text=text,
            tool_calls=calls,
            usage=self._usage(data.get("usage")),
            model=data.get("model") or self.model,
            stop_reason=data.get("stop_reason") or "",
            latency_ms=latency,
            first_token_ms=latency,
        )

    async def _stream(
        self, url: str, payload: dict[str, Any], cancel: CancelToken | None, on_text: TextCallback | None
    ) -> ChatResponse:
        t0 = time.perf_counter()
        first: float | None = None
        usage = Usage()
        model = self.model
        stop = ""
        text_parts: list[str] = []
        blocks: dict[int, dict[str, Any]] = {}
        async for ev in stream_sse(
            self._client, url, payload, self._headers, max_retries=self.max_retries, cancel=cancel
        ):
            try:
                data = ev.json()
            except json.JSONDecodeError:
                continue
            kind = data.get("type") or ev.event
            if kind == "message_start":
                msg = data.get("message") or {}
                model = msg.get("model") or model
                usage = self._usage(msg.get("usage"), usage)
            elif kind == "content_block_start":
                cb = data.get("content_block") or {}
                blocks[data.get("index", len(blocks))] = {
                    "type": cb.get("type"),
                    "id": cb.get("id", ""),
                    "name": cb.get("name", ""),
                    "json": "",
                }
            elif kind == "content_block_delta":
                d = data.get("delta") or {}
                if first is None:
                    first = (time.perf_counter() - t0) * 1000
                if d.get("type") == "text_delta":
                    text_parts.append(d.get("text", ""))
                    if on_text and d.get("text"):
                        on_text(d["text"])
                elif d.get("type") == "input_json_delta":
                    slot = blocks.setdefault(
                        data.get("index", 0), {"type": "tool_use", "id": "", "name": "", "json": ""}
                    )
                    slot["json"] += d.get("partial_json", "")
            elif kind == "message_delta":
                stop = (data.get("delta") or {}).get("stop_reason") or stop
                usage = self._usage(data.get("usage"), usage)
            elif kind == "error":
                err = data.get("error") or {}
                raise ProviderError(
                    f"stream error: {err.get('type', '')}: {err.get('message', err)}",
                    retryable=err.get("type") == "overloaded_error",
                )
            elif kind == "message_stop":
                break
        calls = [
            ToolCall(b["id"], b["name"], parse_arguments(b["json"]), b["json"])
            for _, b in sorted(blocks.items())
            if b["type"] == "tool_use"
        ]
        return ChatResponse(
            text="".join(text_parts),
            tool_calls=calls,
            usage=usage,
            model=model,
            stop_reason=stop,
            latency_ms=(time.perf_counter() - t0) * 1000,
            first_token_ms=first,
        )
