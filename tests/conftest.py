"""Shared pytest fixtures."""

from __future__ import annotations

from typing import Any

import pytest

from tests.payloads import (
    load_daily_authority_dated_fixture,
    load_daily_authority_fixture,
    load_daily_fixture,
    load_daily_site_dated_fixture,
    load_daily_site_fixture,
    load_fixture,
    load_health_advice_fixture,
    load_hourly_site_fixture,
    load_sites_fixture,
    load_species_code_fixture,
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


@pytest.fixture
def hourly_site_payload() -> dict[str, Any]:
    """A realistic hourly single-site payload (deep-copied per test)."""
    return load_hourly_site_fixture()


@pytest.fixture
def daily_site_payload() -> dict[str, Any]:
    """A realistic daily single-site (Latest) payload (deep-copied per test)."""
    return load_daily_site_fixture()


@pytest.fixture
def daily_site_dated_payload() -> dict[str, Any]:
    """A realistic daily single-site (dated) payload (deep-copied per test)."""
    return load_daily_site_dated_fixture()


@pytest.fixture
def daily_authority_payload() -> dict[str, Any]:
    """A realistic daily local-authority (Latest) payload (deep-copied per test)."""
    return load_daily_authority_fixture()


@pytest.fixture
def daily_authority_dated_payload() -> dict[str, Any]:
    """A realistic daily local-authority (dated) payload (deep-copied per test)."""
    return load_daily_authority_dated_fixture()


@pytest.fixture
def species_code_payload() -> dict[str, Any]:
    """A realistic species-by-code payload (deep-copied per test)."""
    return load_species_code_fixture()
