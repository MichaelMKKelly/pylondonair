"""Tests for the data models (immutability, defaults, hashability)."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from pylondonair.models import (
    Authority,
    DailyData,
    HealthAdvice,
    HealthAdviceItem,
    LondonAirData,
    MonitoringSite,
    Pollutant,
    Site,
    SpeciesInfo,
)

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


def make_species_info(**overrides: Any) -> SpeciesInfo:
    base: dict[str, Any] = {
        "code": "NO2",
        "name": "Nitrogen Dioxide",
        "description": "desc",
        "health_effect": "effect",
        "link": "http://example.com",
    }
    base.update(overrides)
    return SpeciesInfo(**base)


def make_monitoring_site(**overrides: Any) -> MonitoringSite:
    base: dict[str, Any] = {
        "site_code": "BG1",
        "site_name": "Barking and Dagenham - Rush Green",
        "local_authority_code": "1",
        "local_authority_name": "Barking and Dagenham",
        "site_type": "Suburban",
        "date_opened": datetime(1999, 11, 2, tzinfo=_LONDON_TZ),
        "date_closed": None,
        "latitude": "51.563752",
        "longitude": "0.177891",
        "latitude_wgs84": "6721627.34498",
        "longitude_wgs84": "19802.7355367",
        "display_offset_x": "0",
        "display_offset_y": "0",
        "data_owner": "Barking and Dagenham",
        "data_manager": "King's College London",
        "site_link": "http://example.com",
    }
    base.update(overrides)
    return MonitoringSite(**base)


def make_health_advice_item(**overrides: Any) -> HealthAdviceItem:
    base: dict[str, Any] = {
        "population": "General population",
        "advice": "Enjoy your usual outdoor activities.",
    }
    base.update(overrides)
    return HealthAdviceItem(**base)


class TestSpeciesInfo:
    def test_immutable(self) -> None:
        info = make_species_info()
        with pytest.raises(dataclasses.FrozenInstanceError):
            info.code = "X"  # type: ignore[misc]

    def test_field_access(self) -> None:
        info = make_species_info()
        assert info.code == "NO2"
        assert info.name == "Nitrogen Dioxide"
        assert info.description == "desc"
        assert info.health_effect == "effect"
        assert info.link == "http://example.com"

    def test_hashable(self) -> None:
        hash(make_species_info())  # should not raise


class TestMonitoringSite:
    def test_immutable(self) -> None:
        site = make_monitoring_site()
        with pytest.raises(dataclasses.FrozenInstanceError):
            site.site_code = "X"  # type: ignore[misc]

    def test_open_site(self) -> None:
        site = make_monitoring_site()
        assert site.date_closed is None
        assert site.latitude == "51.563752"
        assert site.longitude == "0.177891"

    def test_closed_site(self) -> None:
        site = make_monitoring_site(date_closed=datetime(2020, 1, 15, tzinfo=_LONDON_TZ))
        assert site.date_closed == datetime(2020, 1, 15, tzinfo=_LONDON_TZ)

    def test_empty_coordinates(self) -> None:
        site = make_monitoring_site(
            latitude=None,
            longitude=None,
            latitude_wgs84=None,
            longitude_wgs84=None,
        )
        assert site.latitude is None
        assert site.longitude is None
        assert site.latitude_wgs84 is None
        assert site.longitude_wgs84 is None

    def test_hashable(self) -> None:
        hash(make_monitoring_site())  # should not raise


class TestHealthAdviceItem:
    def test_immutable(self) -> None:
        item = make_health_advice_item()
        with pytest.raises(dataclasses.FrozenInstanceError):
            item.population = "X"  # type: ignore[misc]

    def test_field_access(self) -> None:
        item = make_health_advice_item()
        assert item.population == "General population"
        assert item.advice == "Enjoy your usual outdoor activities."

    def test_hashable(self) -> None:
        hash(make_health_advice_item())  # should not raise


class TestHealthAdvice:
    def _make(self, **overrides: Any) -> HealthAdvice:
        base: dict[str, Any] = {
            "band": "Low",
            "lower_index": 1,
            "upper_index": 3,
            "advice": (make_health_advice_item(),),
        }
        base.update(overrides)
        return HealthAdvice(**base)

    def test_immutable(self) -> None:
        advice = self._make()
        with pytest.raises(dataclasses.FrozenInstanceError):
            advice.band = "X"  # type: ignore[misc]

    def test_field_access(self) -> None:
        advice = self._make()
        assert advice.band == "Low"
        assert advice.lower_index == 1
        assert advice.upper_index == 3
        assert len(advice.advice) == 1
        assert isinstance(advice.advice[0], HealthAdviceItem)

    def test_hashable(self) -> None:
        hash(self._make())  # should not raise
