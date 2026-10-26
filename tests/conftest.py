import pytest
import yaml

from rules.config import DEFAULT_CONFIG_PATH, PolicyConfig, load_policy_config


@pytest.fixture(scope="session")
def cfg() -> PolicyConfig:
    """The default profile (rbi_mfin)."""
    return load_policy_config()


@pytest.fixture(scope="session")
def rbi_only() -> PolicyConfig:
    return load_policy_config(profile="rbi_only")


@pytest.fixture
def raw_config() -> dict:
    """A fresh, mutable copy of config.yaml for tests that break it on purpose."""
    return yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
