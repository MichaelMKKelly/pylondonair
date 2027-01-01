"""Tests for the data models (immutability, defaults, hashability)."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from pylondonair.models import Authority, DailyData, LondonAirData, Pollutant, Site

_LONDON_TZ = ZoneInfo("Europe/London")


def make_pollutant(**overrides: Any) -> Pollutant:
    base: dict[str, Any] = {
        "code": "PM10",
        "description": "PM10 Particulate",
        "quality": "Low",
        "index": "2",
        "summary": "PM10 is Low",
    }
    base.update(overrides)
    return Pollutant(**base)


def make_site(**overrides: Any) -> Site:
    base: dict[str, Any] = {
        "site_code": "ME2",
        "site_name": "Merton Road",
        "site_type": "Roadside",
        "latitude": "51.4",
        "longitude": "-0.19",
        "updated": datetime(2017, 8, 3, 3, 0, 0, tzinfo=_LONDON_TZ),
        "pollutants": (),
        "status": "Low",
        "number_of_pollutants": 0,
    }
    base.update(overrides)
    return Site(**base)


def make_authority(**overrides: Any) -> Authority:
    base: dict[str, Any] = {
        "name": "Merton",
        "code": "24",
        "centre_latitude": "51.4",
        "centre_longitude": "-0.19",
        "sites": (),
        "status": "Low",
    }
    base.update(overrides)
    return Authority(**base)


class TestPollutant:
    def test_immutable(self) -> None:
        pollutant = make_pollutant()
        with pytest.raises(dataclasses.FrozenInstanceError):
            pollutant.code = "X"  # type: ignore[misc]

    def test_index_source_default(self) -> None:
        assert make_pollutant().index_source is None

    def test_index_source_set(self) -> None:
        assert make_pollutant(index_source="Trigger").index_source == "Trigger"

    def test_hashable(self) -> None:
        hash(make_pollutant())  # should not raise


class TestSite:
    def test_immutable(self) -> None:
        site = make_site()
        with pytest.raises(dataclasses.FrozenInstanceError):
            site.site_code = "X"  # type: ignore[misc]

    def test_wgs84_defaults(self) -> None:
        site = make_site()
        assert site.latitude_wgs84 is None
        assert site.longitude_wgs84 is None

    def test_wgs84_set(self) -> None:
        site = make_site(latitude_wgs84="6695000.0", longitude_wgs84="-21000.0")
        assert site.latitude_wgs84 == "6695000.0"
        assert site.longitude_wgs84 == "-21000.0"


class TestAuthority:
    def test_immutable(self) -> None:
        authority = make_authority()
        with pytest.raises(dataclasses.FrozenInstanceError):
            authority.name = "X"  # type: ignore[misc]

    def test_wgs84_defaults(self) -> None:
        authority = make_authority()
        assert authority.centre_latitude_wgs84 is None
        assert authority.centre_longitude_wgs84 is None

    def test_status_none(self) -> None:
        assert make_authority(status=None).status is None


class TestLondonAirData:
    def test_immutable(self) -> None:
        data = LondonAirData(group_name="London", time_to_live=38, authorities={})
        with pytest.raises(dataclasses.FrozenInstanceError):
            data.group_name = "X"  # type: ignore[misc]

    def test_not_hashable(self) -> None:
        # ``authorities`` is a dict, so the top-level model is not hashable
        # even though it is frozen.
        data = LondonAirData(group_name="London", time_to_live=38, authorities={})
        with pytest.raises(TypeError):
            hash(data)


class TestDailyData:
    def _make(self, **overrides: Any) -> DailyData:
        base: dict[str, Any] = {
            "group_name": "London",
            "time_to_live": 57,
            "monitoring_index_date": datetime(2026, 12, 31, tzinfo=_LONDON_TZ),
            "authorities": {},
        }
        base.update(overrides)
        return DailyData(**base)

    def test_immutable(self) -> None:
        data = self._make()
        with pytest.raises(dataclasses.FrozenInstanceError):
            data.group_name = "X"  # type: ignore[misc]

    def test_field_access(self) -> None:
        authority = make_authority()
        data = self._make(authorities={"Merton": authority})
        assert data.group_name == "London"
        assert data.time_to_live == 57
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert data.authorities["Merton"] is authority

    def test_composes_authority(self) -> None:
        data = self._make(authorities={"Merton": make_authority()})
        assert isinstance(data.authorities["Merton"], Authority)

    def test_not_hashable(self) -> None:
        # ``authorities`` is a dict, so the top-level model is not hashable
        # even though it is frozen.
        with pytest.raises(TypeError):
            hash(self._make())
