"""Dated price table used for cost estimates and the daily budget.

All prices are USD per 1M tokens, taken from the providers' official pricing
pages on the date given. Prices change: treat every figure as an estimate and
override with :func:`register_price` (Settings will expose overrides later).
Cache *writes* (Anthropic) are billed above the input rate; this table counts
them as regular input, so Anthropic estimates are slightly low on cache misses.
"""

from __future__ import annotations

from dataclasses import dataclass

from wingover.providers.base import Usage

OPENAI_PRICING = "https://platform.openai.com/docs/pricing"
ANTHROPIC_PRICING = "https://docs.anthropic.com/en/docs/about-claude/pricing"
GEMINI_PRICING = "https://ai.google.dev/gemini-api/docs/pricing"
ACCESSED = "2026-12-16"


@dataclass(frozen=True)
class ModelPrice:
    text_in: float
    text_out: float
    cached_in: float | None = None
    audio_in: float | None = None
    audio_out: float | None = None
    image_in: float | None = None
    source: str = ""
    accessed: str = ACCESSED
    note: str = ""


PRICES: dict[str, ModelPrice] = {
    # OpenAI realtime (speech-to-speech). Image input is billed separately (image class).
    "gpt-realtime-2.1": ModelPrice(4.00, 24.00, 0.40, 32.00, 64.00, 5.00, OPENAI_PRICING),
    "gpt-realtime-2.1-mini": ModelPrice(0.60, 2.40, 0.06, 10.00, 20.00, 0.80, OPENAI_PRICING),
    # OpenAI text/vision models, Standard tier, short context (<= 272k input tokens).
    "gpt-6.3-astra": ModelPrice(8.00, 40.00, 0.40, source=OPENAI_PRICING),
    "gpt-6.2-sol": ModelPrice(2.00, 10.00, 0.10, source=OPENAI_PRICING),
    "gpt-6.1-terra": ModelPrice(1.00, 5.00, 0.05, source=OPENAI_PRICING),
    "gpt-6-luna": ModelPrice(0.10, 0.50, 0.01, source=OPENAI_PRICING),
    # Anthropic (base input/output; cached = cache hit price).
    "claude-fable-5-2": ModelPrice(8.00, 40.00, 0.20, source=ANTHROPIC_PRICING),
    "claude-opus-5-5": ModelPrice(4.00, 20.00, 0.20, source=ANTHROPIC_PRICING),
    "claude-sonnet-5-5": ModelPrice(2.00, 10.00, 0.10, source=ANTHROPIC_PRICING),
    "claude-haiku-5-5": ModelPrice(
        0.10, 0.50, 0.01, source=ANTHROPIC_PRICING, note="prompts <= 100k tokens; $0.50/$2.50 above"
    ),
    # Google Gemini (paid tier).
    "gemini-3.8-flash": ModelPrice(
        0.75, 3.75, source=GEMINI_PRICING, note="promotional through 2026-12-31; input $1.50 from 2027-01-01"
    ),
    "gemini-3.5-flash-lite": ModelPrice(0.30, 2.50, source=GEMINI_PRICING),
}

LOCAL_PROVIDERS = frozenset({"ollama", "lmstudio", "llamacpp", "local", "windows", "faster-whisper"})


def register_price(model: str, price: ModelPrice) -> None:
    PRICES[model] = price


def lookup(model: str) -> ModelPrice | None:
    """Exact match, then the longest table key that prefixes ``model`` (dated snapshots)."""
    name = model.split("/")[-1].lower()  # OpenRouter style "vendor/model"
    if name in PRICES:
        return PRICES[name]
    best = max((k for k in PRICES if name.startswith(k)), key=len, default=None)
    return PRICES[best] if best else None


@dataclass(frozen=True)
class CostEstimate:
    usd: float
    known: bool  # False when the model is not in the table (cost reported as 0)
    model: str


def cost(usage: Usage, model: str, provider: str = "") -> CostEstimate:
    if provider.lower() in LOCAL_PROVIDERS:
        return CostEstimate(0.0, True, model)
    price = lookup(model)
    if price is None:
        return CostEstimate(0.0, False, model)
    audio_in = usage.audio_input_tokens if price.audio_in is not None else 0
    audio_out = usage.audio_output_tokens if price.audio_out is not None else 0
    cached = min(usage.cached_input_tokens, max(0, usage.input_tokens - audio_in))
    text_in = max(0, usage.input_tokens - audio_in - cached)
    text_out = max(0, usage.output_tokens - audio_out)
    usd = (
        text_in * price.text_in
        + cached * (price.cached_in if price.cached_in is not None else price.text_in)
        + text_out * price.text_out
        + audio_in * (price.audio_in or 0.0)
        + audio_out * (price.audio_out or 0.0)
    ) / 1_000_000
    return CostEstimate(round(usd, 8), True, model)
