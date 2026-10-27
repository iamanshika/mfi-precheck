from decimal import Decimal

import pytest

from agent.cost import TokenUsage, load_pricing, request_cost_usd, to_inr

PRICING = {
    "models": {
        "m": {"input": 1.0, "output": 5.0, "input_over_100k": 2.0, "output_over_100k": 10.0,
              "cache_write_5m": 1.25, "cache_read": 0.1, "batch_discount": 0.5},
        "flat": {"input": 3.0, "output": 15.0, "cache_write_5m": 3.75, "cache_read": 0.3,
                 "batch_discount": 0.5},
    },
    "fx": {"usd_inr": 90.0},
}


def test_every_token_type_is_priced():
    usage = TokenUsage(input_tokens=1_000_000, output_tokens=1_000_000,
                       cache_creation_input_tokens=1_000_000, cache_read_input_tokens=1_000_000)
    # prompt is over 100k, so the long-prompt input/output rates apply
    assert request_cost_usd(usage, "m", PRICING) == Decimal("2") + Decimal("10") + Decimal("1.25") + Decimal("0.1")


def test_short_prompt_rates_and_batch_discount():
    usage = TokenUsage(input_tokens=2_000, output_tokens=1_000)
    assert request_cost_usd(usage, "m", PRICING) == Decimal("0.007")
    assert request_cost_usd(usage, "m", PRICING, batch=True) == Decimal("0.0035")


def test_model_without_long_prompt_rates():
    usage = TokenUsage(input_tokens=200_000)
    assert request_cost_usd(usage, "flat", PRICING) == Decimal("0.6")


def test_inr_and_usage_addition():
    assert to_inr(Decimal("0.01"), PRICING) == Decimal("0.90")
    total = TokenUsage(input_tokens=1, output_tokens=2) + TokenUsage(input_tokens=3, cache_read_input_tokens=4)
    assert total == TokenUsage(input_tokens=4, output_tokens=2, cache_read_input_tokens=4)


def test_unknown_model():
    with pytest.raises(KeyError, match="no prices"):
        request_cost_usd(TokenUsage(), "nope", PRICING)


def test_repo_pricing_covers_both_eval_models():
    pricing = load_pricing()
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        assert request_cost_usd(TokenUsage(input_tokens=1), model, pricing) > 0
    assert pricing["fx"]["usd_inr"] > 0
