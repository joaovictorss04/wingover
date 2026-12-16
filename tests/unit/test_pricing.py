from __future__ import annotations

import pytest

from wingover.providers.base import Usage
from wingover.providers.pricing import PRICES, cost, lookup


def test_text_model_cost_with_cache():
    u = Usage(input_tokens=1_000_000, output_tokens=100_000, cached_input_tokens=400_000)
    est = cost(u, "gpt-6.1-terra", "openai")
    # 600k * $1 + 400k * $0.05 + 100k * $5 = 0.6 + 0.02 + 0.5
    assert est.known and est.usd == pytest.approx(1.12)


def test_realtime_audio_cost():
    # one minute each way ~ 600 audio tokens in / 1,200 out (illustrative numbers)
    u = Usage(input_tokens=1_000, output_tokens=1_300, audio_input_tokens=600, audio_output_tokens=1_200)
    est = cost(u, "gpt-realtime-2.1-mini", "openai")
    expected = (400 * 0.60 + 600 * 10.00 + 100 * 2.40 + 1_200 * 20.00) / 1e6
    assert est.usd == pytest.approx(expected)


def test_dated_snapshot_and_openrouter_names_resolve():
    assert lookup("gpt-6.1-terra-2026-10-01") is PRICES["gpt-6.1-terra"]
    assert lookup("anthropic/claude-sonnet-5-5") is PRICES["claude-sonnet-5-5"]


def test_unknown_and_local_models():
    u = Usage(input_tokens=10, output_tokens=10)
    unknown = cost(u, "mystery-model", "openai")
    assert unknown.usd == 0 and not unknown.known
    local = cost(u, "qwen3-vl-8b-instruct", "llamacpp")
    assert local.usd == 0 and local.known


def test_every_entry_has_source_and_date():
    for name, p in PRICES.items():
        assert p.source.startswith("https://"), name
        assert p.accessed == "2026-12-16", name
