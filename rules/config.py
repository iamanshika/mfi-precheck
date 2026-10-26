"""Loads rules/config.yaml and resolves one named rule profile."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from agent.schemas import DocType

DEFAULT_CONFIG_PATH = Path(__file__).with_name("config.yaml")

# The params each rule's code reads. A rule in config must match this exactly.
RULE_PARAMS: dict[str, set[str]] = {
    "R1": {"max_annual_income"},
    "R2": {"max_repayment_ratio"},
    "R3": {"max_lenders"},
    "R4": {"max_indebtedness"},
    "P1": {"min_age", "max_age"},
    "P2": {"max_divergence"},
}


class ConfigError(ValueError):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RuleDefinition(_Strict):
    label: str = Field(min_length=1)
    kind: Literal["regulation", "lender_policy"]
    source: str = Field(min_length=1)
    params: dict[str, Decimal]


class ProfileEntry(_Strict):
    enabled: bool
    params: dict[str, Decimal] = Field(default_factory=dict)


class ConfigFile(_Strict):
    default_profile: str
    confidence_threshold: float = Field(ge=0, le=1)
    required_fields: dict[DocType, list[str]]
    rules: dict[str, RuleDefinition]
    profiles: dict[str, dict[str, ProfileEntry]]


class ActiveRule(_Strict):
    rule_id: str
    label: str
    kind: Literal["regulation", "lender_policy"]
    source: str
    enabled: bool
    params: dict[str, Decimal]


class PolicyConfig(_Strict):
    """One resolved profile: what policy.py actually runs against."""

    profile: str
    confidence_threshold: float
    required_fields: dict[DocType, list[str]]
    rules: dict[str, ActiveRule]

    def enabled(self, rule_id: str) -> bool:
        return self.rules[rule_id].enabled

    def param(self, rule_id: str, name: str) -> Decimal:
        return self.rules[rule_id].params[name]


def load_policy_config(
    path: Path = DEFAULT_CONFIG_PATH, profile: str | None = None
) -> PolicyConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return build_policy_config(raw, profile)


def build_policy_config(raw: dict, profile: str | None = None) -> PolicyConfig:
    """Validate the whole config (every profile, not just the active one), then resolve `profile`."""
    config = ConfigFile.model_validate(raw)
    _check_rules(config)
    for name, entries in config.profiles.items():
        _check_profile(config, name, entries)

    name = profile or config.default_profile
    if name not in config.profiles:
        raise ConfigError(f"unknown profile {name!r}; available: {sorted(config.profiles)}")

    entries = config.profiles[name]
    return PolicyConfig(
        profile=name,
        confidence_threshold=config.confidence_threshold,
        required_fields=config.required_fields,
        rules={
            rule_id: ActiveRule(
                rule_id=rule_id,
                label=rule.label,
                kind=rule.kind,
                source=rule.source,
                enabled=entries[rule_id].enabled,
                params={**rule.params, **entries[rule_id].params},
            )
            for rule_id, rule in config.rules.items()
        },
    )


def _check_rules(config: ConfigFile) -> None:
    if set(config.rules) != set(RULE_PARAMS):
        raise ConfigError(
            f"rules must define exactly {sorted(RULE_PARAMS)}; got {sorted(config.rules)}"
        )
    for rule_id, rule in config.rules.items():
        if set(rule.params) != RULE_PARAMS[rule_id]:
            raise ConfigError(
                f"{rule_id} params must be {sorted(RULE_PARAMS[rule_id])}; got {sorted(rule.params)}"
            )


def _check_profile(config: ConfigFile, name: str, entries: dict[str, ProfileEntry]) -> None:
    if set(entries) != set(RULE_PARAMS):
        raise ConfigError(
            f"profile {name!r} must switch every rule on or off explicitly: "
            f"expected {sorted(RULE_PARAMS)}, got {sorted(entries)}"
        )
    for rule_id, entry in entries.items():
        unknown = set(entry.params) - RULE_PARAMS[rule_id]
        if unknown:
            raise ConfigError(f"profile {name!r} overrides unknown {rule_id} params {sorted(unknown)}")
