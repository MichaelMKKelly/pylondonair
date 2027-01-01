"""Payload builders and fixture loading for the test suite.

These helpers construct realistic and edge-case API payloads so the parser and
client tests can be written as compact table rows.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture() -> dict[str, Any]:
    """Load the realistic full-payload fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "london_air.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def make_species(
    code: str = "PM10",
    band: str = "Low",
    index: str = "2",
    index_source: str | None = "Trigger",
) -> dict[str, Any]:
    """Build a single ``Species`` dict."""
    species: dict[str, Any] = {
        "@SpeciesCode": code,
        "@SpeciesDescription": f"{code} description",
        "@AirQualityIndex": index,
        "@AirQualityBand": band,
    }
    if index_source is not None:
        species["@IndexSource"] = index_source
    return species


def make_site(
    site_name: str = "Test - Site",
    species: Any = None,
    bulletin_date: str = "2017-08-03 03:00:00",
    include_wgs84: bool = True,
) -> dict[str, Any]:
    """Build a single ``Site`` dict."""
    site: dict[str, Any] = {
        "@BulletinDate": bulletin_date,
        "@SiteCode": "T1",
        "@SiteName": site_name,
        "@SiteType": "Roadside",
        "@Latitude": "51.0",
        "@Longitude": "-0.1",
    }
    if include_wgs84:
        site["@LatitudeWGS84"] = "6695000.0"
        site["@LongitudeWGS84"] = "-21000.0"
    if species is not None:
        site["Species"] = species
    return site


def make_authority(
    name: str = "Test",
    sites: Any = None,
    include_wgs84: bool = True,
) -> dict[str, Any]:
    """Build a single ``LocalAuthority`` dict."""
    authority: dict[str, Any] = {
        "@LocalAuthorityCode": "1",
        "@LocalAuthorityName": name,
        "@LaCentreLatitude": "51.0",
        "@LaCentreLongitude": "-0.1",
    }
    if include_wgs84:
        authority["@LaCentreLatitudeWGS84"] = "6695000.0"
        authority["@LaCentreLongitudeWGS84"] = "-21000.0"
    if sites is not None:
        authority["Site"] = sites
    return authority


def make_payload(
    authorities: Any,
    group_name: str = "London",
    time_to_live: Any = "38",
) -> dict[str, Any]:
    """Build a full payload with the given ``LocalAuthority`` value."""
    hourly: dict[str, Any] = {
        "@GroupName": group_name,
        "LocalAuthority": authorities,
    }
    if time_to_live is not None:
        hourly["@TimeToLive"] = time_to_live
    return {"HourlyAirQualityIndex": hourly}


def make_daily_payload(
    authorities: Any,
    group_name: str = "London",
    time_to_live: Any = "50",
    monitoring_index_date: str | None = "2026-10-23 00:00:00",
) -> dict[str, Any]:
    """Build a full daily payload with the given ``LocalAuthority`` value."""
    daily: dict[str, Any] = {
        "@GroupName": group_name,
        "LocalAuthority": authorities,
    }
    if time_to_live is not None:
        daily["@TimeToLive"] = time_to_live
    if monitoring_index_date is not None:
        daily["@MonitoringIndexDate"] = monitoring_index_date
    return {"DailyAirQualityIndex": daily}


def load_daily_fixture() -> dict[str, Any]:
    """Load the realistic daily-payload fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "daily_air.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)
