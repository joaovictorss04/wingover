"""Google Gemini through Google's official OpenAI-compatible endpoint.

Base URL: ``https://generativelanguage.googleapis.com/v1beta/openai`` with the
Gemini API key as a Bearer token (docs: https://ai.google.dev/gemini-api/docs/openai,
accessed 2026-12-16). Google labels this compatibility layer as beta; parameters
it does not support are dropped by the generic downgrade logic in
``OpenAICompatibleChat``.

Future work: a native client for the Gemini Live API (bidirectional audio/video
over WebSocket) to offer a second speech-to-speech provider.
"""

from __future__ import annotations

import httpx

from wingover.providers.openai_compat import OpenAICompatibleChat

GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class GeminiChat(OpenAICompatibleChat):
    provider_name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        base_url: str = GEMINI_OPENAI_BASE_URL,
        timeout_s: float = 60.0,
        stream: bool = True,
        client: httpx.AsyncClient | None = None,
        reasoning_effort: str | None = None,
    ) -> None:
        super().__init__(
            model,
            base_url,
            api_key,
            provider_name="gemini",
            timeout_s=timeout_s,
            stream=stream,
            client=client,
            use_max_completion_tokens=False,
            reasoning_effort=reasoning_effort,
        )
        # stream_options.include_usage is attempted; it is dropped automatically if rejected.
        self._no_stream_options = False
