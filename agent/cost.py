"""₹ cost of model calls, from config/pricing.yaml. No price is hardcoded here."""

from __future__ import annotations

from decimal import Decimal
from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel

PRICING_PATH = Path(__file__).resolve().parent.parent / "config" / "pricing.yaml"
MILLION = Decimal(1_000_000)
LONG_PROMPT_TOKENS = 100_000  # above this, *_over_100k rates apply where the model has them


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(**{k: getattr(self, k) + getattr(other, k) for k in TokenUsage.model_fields})

    @property
    def prompt_tokens(self) -> int:
        return self.input_tokens + self.cache_creation_input_tokens + self.cache_read_input_tokens


@cache
def load_pricing(path: Path = PRICING_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _rate(prices: dict, key: str) -> Decimal:
    return Decimal(str(prices[key])) / MILLION


def request_cost_usd(usage: TokenUsage, model: str, pricing: dict, batch: bool = False) -> Decimal:
    """Cost of one request. Long-prompt rates are decided per request, so sum
    per-request costs rather than pricing summed usage."""
    try:
        prices = pricing["models"][model]
    except KeyError:
        raise KeyError(f"no prices for {model!r} in pricing.yaml") from None
    long = usage.prompt_tokens > LONG_PROMPT_TOKENS and "input_over_100k" in prices
    cost = (
        usage.input_tokens * _rate(prices, "input_over_100k" if long else "input")
        + usage.output_tokens * _rate(prices, "output_over_100k" if long else "output")
        + usage.cache_creation_input_tokens * _rate(prices, "cache_write_5m")
        + usage.cache_read_input_tokens * _rate(prices, "cache_read")
    )
    if batch:
        cost *= Decimal(str(prices["batch_discount"]))
    return cost


def to_inr(usd: Decimal, pricing: dict) -> Decimal:
    return usd * Decimal(str(pricing["fx"]["usd_inr"]))
