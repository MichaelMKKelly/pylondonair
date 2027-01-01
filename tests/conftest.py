"""Shared pytest fixtures."""

from __future__ import annotations

from typing import Any

import pytest

from tests.payloads import (
    load_daily_fixture,
    load_fixture,
    load_health_advice_fixture,
    load_sites_fixture,
    load_species_fixture,
)


@pytest.fixture
def payload() -> dict[str, Any]:
    """A realistic full API payload (deep-copied per test)."""
    return load_fixture()


@pytest.fixture
def daily_payload() -> dict[str, Any]:
    """A realistic full daily API payload (deep-copied per test)."""
    return load_daily_fixture()


@pytest.fixture
def species_payload() -> dict[str, Any]:
    """A realistic species-list payload (deep-copied per test)."""
    return load_species_fixture()


@pytest.fixture
def sites_payload() -> dict[str, Any]:
    """A realistic monitoring-sites payload (deep-copied per test)."""
    return load_sites_fixture()


@pytest.fixture
def health_advice_payload() -> dict[str, Any]:
    """A realistic index-health-advice payload (deep-copied per test)."""
    return load_health_advice_fixture()
