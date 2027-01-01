"""Shared pytest fixtures."""

from __future__ import annotations

from typing import Any

import pytest

from tests.payloads import load_daily_fixture, load_fixture


@pytest.fixture
def payload() -> dict[str, Any]:
    """A realistic full API payload (deep-copied per test)."""
    return load_fixture()


@pytest.fixture
def daily_payload() -> dict[str, Any]:
    """A realistic full daily API payload (deep-copied per test)."""
    return load_daily_fixture()
