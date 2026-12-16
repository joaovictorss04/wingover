"""Shared HTTP plumbing for model providers: client factory, retries with
exponential backoff + jitter (honouring ``Retry-After``), an SSE parser and
cancellation that aborts in-flight requests/streams quickly.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass
from typing import Any

import httpx

from wingover.core.cancellation import Cancelled, CancelToken
from wingover.providers.base import ProviderError

log = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})
USER_AGENT = "Wingover/0.1 (+open-source desktop agent)"


def make_client(timeout_s: float = 60.0, headers: dict[str, str] | None = None) -> httpx.AsyncClient:
    """A client with a short connect timeout and a generous read timeout for streams."""
    timeout = httpx.Timeout(timeout_s, connect=min(10.0, timeout_s))
    base_headers = {"User-Agent": USER_AGENT}
    base_headers.update(headers or {})
    return httpx.AsyncClient(timeout=timeout, headers=base_headers, follow_redirects=False)


def backoff_delay(attempt: int, retry_after: str | None = None, base: float = 0.5, cap: float = 8.0) -> float:
    """Delay before retry ``attempt`` (0-based). ``Retry-After`` (seconds) wins when present."""
    if retry_after:
        try:
            return max(0.0, min(float(retry_after), 60.0))
        except ValueError:
            pass
    exp = min(cap, base * (2**attempt))
    return exp / 2 + random.uniform(0, exp / 2)  # noqa: S311 - jitter, not crypto


def _error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return (resp.text or "")[:500]
    err = data.get("error", data) if isinstance(data, dict) else data
    if isinstance(err, dict):
        return str(err.get("message") or err.get("type") or err)[:500]
    return str(err)[:500]


async def _sleep(delay: float, cancel: CancelToken | None) -> None:
    if cancel is None:
        await asyncio.sleep(delay)
        return
    try:
        await asyncio.wait_for(cancel.wait_async(), timeout=delay)
    except TimeoutError:
        return
    raise Cancelled(cancel.reason)


def _closer(loop: asyncio.AbstractEventLoop, resp: httpx.Response) -> Callable[[str], None]:
    """Cancel callback (may run on any thread) that closes ``resp`` on its loop."""

    def schedule() -> None:
        fut = asyncio.ensure_future(resp.aclose())
        _BACKGROUND.add(fut)
        fut.add_done_callback(_BACKGROUND.discard)

    def close(_reason: str) -> None:
        loop.call_soon_threadsafe(schedule)

    return close


_BACKGROUND: set[asyncio.Future[None]] = set()


@dataclass
class SSEEvent:
    event: str
    data: str

    def json(self) -> Any:
        return json.loads(self.data)


def parse_sse_lines(lines: Iterable[str]) -> Iterable[SSEEvent]:
    """Parse Server-Sent Events from an iterable of text lines (sync variant, used in tests)."""
    parser = _SSEParser()
    for line in lines:
        ev = parser.feed(line)
        if ev is not None:
            yield ev
    ev = parser.flush()
    if ev is not None:
        yield ev


class _SSEParser:
    def __init__(self) -> None:
        self.event = ""
        self.data: list[str] = []

    def feed(self, line: str) -> SSEEvent | None:
        line = line.rstrip("\r\n")
        if line == "":
            return self.flush()
        if line.startswith(":"):
            return None
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "event":
            self.event = value
        elif field == "data":
            self.data.append(value)
        return None

    def flush(self) -> SSEEvent | None:
        if not self.data and not self.event:
            return None
        ev = SSEEvent(self.event or "message", "\n".join(self.data))
        self.event, self.data = "", []
        return ev


async def post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    *,
    max_retries: int = 2,
    cancel: CancelToken | None = None,
) -> dict[str, Any]:
    """POST JSON with retries; returns the decoded JSON body or raises ProviderError."""
    for attempt in range(max_retries + 1):
        if cancel is not None:
            cancel.raise_if_cancelled()
        try:
            coro = client.post(url, json=payload, headers=headers)
            resp: httpx.Response = await (cancel.run(coro) if cancel else coro)  # type: ignore[assignment]
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            if attempt >= max_retries:
                raise ProviderError(f"network error: {exc}", retryable=True) from exc
            await _sleep(backoff_delay(attempt), cancel)
            continue
        if resp.status_code < 400:
            return resp.json()
        if resp.status_code in RETRYABLE_STATUS and attempt < max_retries:
            await _sleep(backoff_delay(attempt, resp.headers.get("retry-after")), cancel)
            continue
        raise ProviderError(
            f"HTTP {resp.status_code}: {_error_message(resp)}",
            status=resp.status_code,
            retryable=resp.status_code in RETRYABLE_STATUS,
        )
    raise ProviderError("retries exhausted", retryable=True)  # pragma: no cover


async def stream_sse(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    *,
    max_retries: int = 2,
    cancel: CancelToken | None = None,
) -> AsyncIterator[SSEEvent]:
    """POST and yield SSE events. Retries only happen before the first byte is read.

    Cancellation closes the underlying response, so a blocked read returns promptly.
    """
    for attempt in range(max_retries + 1):
        if cancel is not None:
            cancel.raise_if_cancelled()
        request = client.build_request("POST", url, json=payload, headers=headers)
        try:
            resp = await client.send(request, stream=True)
        except (httpx.TransportError, httpx.TimeoutException) as exc:
            if attempt >= max_retries:
                raise ProviderError(f"network error: {exc}", retryable=True) from exc
            await _sleep(backoff_delay(attempt), cancel)
            continue
        if resp.status_code >= 400:
            await resp.aread()
            await resp.aclose()
            if resp.status_code in RETRYABLE_STATUS and attempt < max_retries:
                await _sleep(backoff_delay(attempt, resp.headers.get("retry-after")), cancel)
                continue
            raise ProviderError(
                f"HTTP {resp.status_code}: {_error_message(resp)}",
                status=resp.status_code,
                retryable=resp.status_code in RETRYABLE_STATUS,
            )
        remove = cancel.on_cancel(_closer(asyncio.get_running_loop(), resp)) if cancel else (lambda: None)
        parser = _SSEParser()
        try:
            async for line in resp.aiter_lines():
                if cancel is not None and cancel.cancelled:
                    raise Cancelled(cancel.reason)
                ev = parser.feed(line)
                if ev is not None:
                    yield ev
            ev = parser.flush()
            if ev is not None:
                yield ev
        except (httpx.StreamClosed, httpx.ReadError, httpx.RemoteProtocolError) as exc:
            if cancel is not None and cancel.cancelled:
                raise Cancelled(cancel.reason) from exc
            raise ProviderError(f"stream interrupted: {exc}", retryable=True) from exc
        finally:
            remove()
            await resp.aclose()
        return
