"""OpenAI Chat Completions–compatible provider.

One implementation serves OpenAI, OpenRouter, Google Gemini (OpenAI-compatible
endpoint), Ollama, LM Studio, llama.cpp ``llama-server`` and any other server
exposing ``POST {base_url}/chat/completions``.

Message-shape contract with the agent loop:
* ``role="tool"`` messages carry text only; screenshots produced by tools are
  sent in a following ``role="user"`` message (only user messages carry images).
* Assistant messages with tool calls may also have text; ``content`` is sent as
  ``null`` when empty.

Graceful degradation: when a server rejects ``stream_options``, ``tools`` or
image parts (HTTP 400/422 mentioning them), the request is retried without the
offending feature and the provider remembers it for later calls.
"""

from __future__ import annotations

import json
import re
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
    to_openai_tools,
)
from wingover.providers.http import make_client, post_json, stream_sse

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_arguments(raw: str) -> dict[str, Any]:
    """Parse tool-call arguments, tolerating code fences and empty strings."""
    raw = (raw or "").strip()
    if not raw:
        return {}
    for candidate in (raw, _FENCE.sub("", raw).strip()):
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        return value if isinstance(value, dict) else {"value": value}
    return {"_raw": raw, "_error": "arguments were not valid JSON"}


def count_images(messages: list[Message]) -> int:
    return sum(len(m.images) for m in messages)


class OpenAICompatibleChat(ChatProvider):
    provider_name = "openai_compatible"

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: str | None = None,
        *,
        provider_name: str = "openai_compatible",
        extra_headers: dict[str, str] | None = None,
        timeout_s: float = 60.0,
        stream: bool = True,
        max_retries: int = 2,
        client: httpx.AsyncClient | None = None,
        use_max_completion_tokens: bool | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        super().__init__(model)
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.stream = stream
        self.max_retries = max_retries
        self.reasoning_effort = reasoning_effort
        self._headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            self._headers["Authorization"] = f"Bearer {api_key}"
        if provider_name == "openrouter":
            self._headers.setdefault("X-Title", "Wingover")
        self._headers.update(extra_headers or {})
        self._client = client or make_client(timeout_s)
        self._owns_client = client is None
        # OpenAI's newer models require max_completion_tokens; most compatible servers use max_tokens.
        self._max_completion = (
            use_max_completion_tokens if use_max_completion_tokens is not None else provider_name == "openai"
        )
        self._no_stream_options = False  # tried everywhere; disabled automatically if a server rejects it
        self._no_tools = False
        self._no_images = False

    @property
    def supports_vision(self) -> bool:
        return not self._no_images

    @property
    def supports_tools(self) -> bool:
        return not self._no_tools

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    # -- request building ---------------------------------------------------
    def _convert_message(self, m: Message) -> dict[str, Any]:
        if m.role == "tool":
            return {"role": "tool", "tool_call_id": m.tool_call_id or "", "content": m.plain_text}
        if m.role == "assistant":
            text = m.plain_text
            msg: dict[str, Any] = {"role": "assistant", "content": text or None}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": tc.raw_arguments or json.dumps(tc.arguments, ensure_ascii=False),
                        },
                    }
                    for tc in m.tool_calls
                ]
            return msg
        if m.role == "system":
            return {"role": "system", "content": m.plain_text}
        # user
        images = m.images if m.role == "user" else []
        if not images or self._no_images:
            text = m.plain_text
            if images and self._no_images:
                text += f"\n[{len(images)} image(s) omitted: this model/server does not accept images]"
            return {"role": "user", "content": text}
        parts: list[dict[str, Any]] = []
        for p in m.content:
            if isinstance(p, TextPart):
                parts.append({"type": "text", "text": p.text})
            elif isinstance(p, ImagePart):
                parts.append({"type": "image_url", "image_url": {"url": p.data_url, "detail": p.detail}})
        return {"role": "user", "content": parts}

    def build_payload(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        temperature: float | None,
        max_tokens: int,
        stream: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [self._convert_message(m) for m in messages],
        }
        payload["max_completion_tokens" if self._max_completion else "max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if tools and not self._no_tools:
            payload["tools"] = to_openai_tools(tools)
            payload["tool_choice"] = "auto"
        if stream:
            payload["stream"] = True
            if not self._no_stream_options:
                payload["stream_options"] = {"include_usage": True}
        return payload

    # -- main entry ----------------------------------------------------------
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
        url = f"{self.base_url}/chat/completions"
        for _ in range(4):  # at most one downgrade per feature
            stream = self.stream
            payload = self.build_payload(messages, tools, temperature, max_tokens, stream)
            try:
                if stream:
                    resp = await self._chat_stream(url, payload, cancel, on_text)
                else:
                    resp = await self._chat_once(url, payload, cancel, on_text)
            except ProviderError as exc:
                if not self._downgrade(exc, payload):
                    raise
                continue
            resp.usage.image_count = 0 if self._no_images else count_images(messages)
            return resp
        raise ProviderError("request failed after feature downgrades")

    def _downgrade(self, exc: ProviderError, payload: dict[str, Any]) -> bool:
        if exc.status not in (400, 404, 415, 422, 500, 501):
            return False
        msg = str(exc).lower()
        if "stream_options" in payload and ("stream_options" in msg or "include_usage" in msg):
            self._no_stream_options = True
            return True
        if "tools" in payload and re.search(r"\btools?\b|function|tool_choice", msg):
            self._no_tools = True
            return True
        if not self._no_images and re.search(r"image|vision|multimodal|image_url", msg):
            self._no_images = True
            return True
        if payload.get("stream") and "stream" in msg:
            self.stream = False
            return True
        return False

    async def _chat_once(
        self,
        url: str,
        payload: dict[str, Any],
        cancel: CancelToken | None,
        on_text: TextCallback | None,
    ) -> ChatResponse:
        t0 = time.perf_counter()
        data = await post_json(
            self._client, url, payload, self._headers, max_retries=self.max_retries, cancel=cancel
        )
        latency = (time.perf_counter() - t0) * 1000
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError(f"no choices in response: {str(data)[:200]}")
        msg = choices[0].get("message") or {}
        text = msg.get("content") or ""
        if isinstance(text, list):  # some servers return content parts
            text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
        if text and on_text:
            on_text(text)
        calls = []
        for i, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function") or {}
            raw = fn.get("arguments") or ""
            if isinstance(raw, dict):  # Ollama native style
                raw = json.dumps(raw)
            calls.append(
                ToolCall(
                    id=tc.get("id") or f"call_{i}",
                    name=fn.get("name", ""),
                    arguments=parse_arguments(raw),
                    raw_arguments=raw,
                )
            )
        return ChatResponse(
            text=text,
            tool_calls=calls,
            usage=self._usage(data.get("usage")),
            model=data.get("model") or self.model,
            stop_reason=choices[0].get("finish_reason") or "",
            latency_ms=latency,
            first_token_ms=latency,
        )

    async def _chat_stream(
        self,
        url: str,
        payload: dict[str, Any],
        cancel: CancelToken | None,
        on_text: TextCallback | None,
    ) -> ChatResponse:
        t0 = time.perf_counter()
        first: float | None = None
        text_parts: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        usage = Usage()
        model = self.model
        finish = ""
        async for ev in stream_sse(
            self._client, url, payload, self._headers, max_retries=self.max_retries, cancel=cancel
        ):
            if ev.data.strip() == "[DONE]":
                break
            try:
                chunk = ev.json()
            except json.JSONDecodeError:
                continue
            if "error" in chunk:
                err = chunk["error"]
                raise ProviderError(str(err.get("message", err) if isinstance(err, dict) else err))
            model = chunk.get("model") or model
            if chunk.get("usage"):
                usage = self._usage(chunk["usage"])
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                content = delta.get("content")
                if content:
                    if first is None:
                        first = (time.perf_counter() - t0) * 1000
                    text_parts.append(content)
                    if on_text:
                        on_text(content)
                for pos, tc in enumerate(delta.get("tool_calls") or []):
                    if first is None:
                        first = (time.perf_counter() - t0) * 1000
                    idx = tc.get("index", pos)
                    slot = calls.setdefault(idx, {"id": "", "name": "", "args": ""})
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name") and not slot["name"]:
                        slot["name"] = fn["name"]
                    args = fn.get("arguments")
                    if isinstance(args, dict):
                        slot["args"] = json.dumps(args)
                    elif args:
                        slot["args"] += args
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
        tool_calls = [
            ToolCall(
                id=s["id"] or f"call_{i}",
                name=s["name"],
                arguments=parse_arguments(s["args"]),
                raw_arguments=s["args"],
            )
            for i, s in sorted(calls.items())
            if s["name"]
        ]
        return ChatResponse(
            text="".join(text_parts),
            tool_calls=tool_calls,
            usage=usage,
            model=model,
            stop_reason=finish,
            latency_ms=(time.perf_counter() - t0) * 1000,
            first_token_ms=first,
        )

    @staticmethod
    def _usage(u: dict[str, Any] | None) -> Usage:
        if not u:
            return Usage()
        details = u.get("prompt_tokens_details") or {}
        out_details = u.get("completion_tokens_details") or {}
        return Usage(
            input_tokens=int(u.get("prompt_tokens") or u.get("input_tokens") or 0),
            output_tokens=int(u.get("completion_tokens") or u.get("output_tokens") or 0),
            cached_input_tokens=int(details.get("cached_tokens") or 0),
            audio_input_tokens=int(details.get("audio_tokens") or 0),
            audio_output_tokens=int(out_details.get("audio_tokens") or 0),
        )
