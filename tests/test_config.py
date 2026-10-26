"""rules/config.yaml: thresholds, sources and rule profiles."""

from decimal import Decimal

import pytest
import yaml
from pydantic import ValidationError

from agent.schemas import Route
from rules.config import ConfigError, build_policy_config, load_policy_config
from rules.policy import evaluate, route_decision
from tests.factories import extraction, inputs, loan

ALL_RULES = ["R1", "R2", "R3", "R4", "P1", "P2"]


def test_default_profile_is_rbi_mfin_with_every_rule_on(cfg):
    assert cfg.profile == "rbi_mfin"
    assert all(cfg.enabled(r) for r in ALL_RULES)


def test_rbi_only_switches_off_the_mfin_guardrails(rbi_only):
    assert not rbi_only.enabled("R3")
    assert not rbi_only.enabled("R4")
    assert all(rbi_only.enabled(r) for r in ["R1", "R2", "P1", "P2"])


def test_thresholds_match_the_policy_table(cfg):
    assert cfg.param("R1", "max_annual_income") == Decimal(300_000)
    assert cfg.param("R2", "max_repayment_ratio") == Decimal("0.50")
    assert cfg.param("R3", "max_lenders") == 3
    assert cfg.param("R4", "max_indebtedness") == Decimal(200_000)
    assert (cfg.param("P1", "min_age"), cfg.param("P1", "max_age")) == (18, 60)
    assert cfg.param("P2", "max_divergence") == Decimal("0.30")
    assert cfg.confidence_threshold == 0.75


def test_every_rule_cites_a_source_and_lender_policy_is_labelled(cfg):
    for rule in cfg.rules.values():
        assert rule.source.strip()
    assert {r.rule_id for r in cfg.rules.values() if r.kind == "lender_policy"} == {"P1", "P2"}


def test_switching_profile_changes_the_route_for_mfin_breaches(cfg, rbi_only):
    # 3 existing MFI lenders + this one = 4, and ₹1,80,000 + ₹50,000 new = ₹2,30,000:
    # breaches R3 and R4 only.
    over_mfin = inputs(
        loans=tuple(loan(lender=f"Synthetic MFI {x}", outstanding=60_000) for x in "ABC")
    )
    under_mfin = route_decision(evaluate(over_mfin, cfg), extraction(cfg), cfg)
    under_rbi = route_decision(evaluate(over_mfin, rbi_only), extraction(rbi_only), rbi_only)

    assert under_mfin.route is Route.RETURN
    assert {f.code for f in under_mfin.flags} == {"D6", "D7"}
    assert under_rbi.route is Route.READY
    assert under_rbi.profile == "rbi_only"


def test_profile_params_override_base_thresholds(raw_config):
    raw_config["profiles"]["strict_lender"] = {
        **raw_config["profiles"]["rbi_mfin"],
        "P1": {"enabled": True, "params": {"max_age": 55}},
    }
    strict = build_policy_config(raw_config, "strict_lender")
    assert strict.param("P1", "max_age") == 55
    assert strict.param("P1", "min_age") == 18


def test_all_rules_off_evaluates_nothing(raw_config):
    raw_config["profiles"]["none"] = {r: {"enabled": False} for r in ALL_RULES}
    assert evaluate(inputs(), build_policy_config(raw_config, "none")) == []


def test_load_from_explicit_path(tmp_path, raw_config):
    raw_config["confidence_threshold"] = 0.9
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw_config), encoding="utf-8")
    assert load_policy_config(path).confidence_threshold == 0.9


# --- the loader refuses broken config ---------------------------------------

def test_unknown_profile(raw_config):
    with pytest.raises(ConfigError, match="unknown profile"):
        build_policy_config(raw_config, "no_such_profile")


def test_profile_must_switch_every_rule_explicitly(raw_config):
    del raw_config["profiles"]["rbi_only"]["R4"]
    with pytest.raises(ConfigError, match="rbi_only"):
        build_policy_config(raw_config)  # checked even when it is not the active profile


def test_profile_cannot_name_an_unknown_rule(raw_config):
    raw_config["profiles"]["rbi_mfin"]["R9"] = {"enabled": True}
    with pytest.raises(ConfigError, match="R9"):
        build_policy_config(raw_config)


def test_rules_section_must_define_every_rule(raw_config):
    del raw_config["rules"]["R4"]
    with pytest.raises(ConfigError, match="R4"):
        build_policy_config(raw_config)


def test_rule_must_have_its_expected_params(raw_config):
    raw_config["rules"]["R1"]["params"] = {"cap": 300_000}
    with pytest.raises(ConfigError, match="max_annual_income"):
        build_policy_config(raw_config)


def test_profile_cannot_override_an_unknown_param(raw_config):
    raw_config["profiles"]["rbi_mfin"]["R2"]["params"] = {"max_ratio": 0.4}
    with pytest.raises(ConfigError, match="max_ratio"):
        build_policy_config(raw_config)


def test_rule_without_source_is_rejected(raw_config):
    raw_config["rules"]["R1"]["source"] = ""
    with pytest.raises(ValidationError):
        build_policy_config(raw_config)
