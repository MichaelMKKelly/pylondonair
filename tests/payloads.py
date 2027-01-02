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


def make_species_entry(**overrides: Any) -> dict[str, Any]:
    """Build a single species-list ``Species`` entry.

    Defaults to a realistic entry (NO2); pass overrides to exercise edge
    cases.
    """
    entry: dict[str, Any] = {
        "@SpeciesCode": "NO2",
        "@SpeciesName": "Nitrogen Dioxide",
        "@Description": "Nitrogen Dioxide is a toxic gas.",
        "@HealthEffect": "Can aggravate respiratory conditions.",
        "@Link": "http://www.londonair.org.uk/LondonAir/guide/WhatIsNO2.aspx",
    }
    entry.update(overrides)
    return entry


def make_species_payload(species: Any = None) -> dict[str, Any]:
    """Build a species-list payload with the given ``Species`` value.

    If ``species`` is ``None`` the ``Species`` key maps to ``None`` (the
    missing-key error path).
    """
    return {"AirQualitySpecies": {"Species": species}}


def make_site_entry(**overrides: Any) -> dict[str, Any]:
    """Build a single monitoring-sites ``Site`` entry.

    Defaults to a realistic open site (BG1); pass overrides to exercise edge
    cases (empty coordinates, a closed date, etc.).
    """
    entry: dict[str, Any] = {
        "@LocalAuthorityCode": "1",
        "@LocalAuthorityName": "Barking and Dagenham",
        "@SiteCode": "BG1",
        "@SiteName": "Barking and Dagenham - Rush Green",
        "@SiteType": "Suburban",
        "@DateClosed": "",
        "@DateOpened": "1999-11-02 00:00:00",
        "@Latitude": "51.563752",
        "@Longitude": "0.177891",
        "@LatitudeWGS84": "6721627.34498",
        "@LongitudeWGS84": "19802.7355367",
        "@DisplayOffsetX": "0",
        "@DisplayOffsetY": "0",
        "@DataOwner": "Barking and Dagenham",
        "@DataManager": "King's College London",
        "@SiteLink": "http://www.londonair.org.uk/london/asp/publicdetails.asp?site=BG1",
    }
    entry.update(overrides)
    return entry


def make_sites_payload(sites: Any = None) -> dict[str, Any]:
    """Build a monitoring-sites payload with the given ``Site`` value.

    If ``sites`` is ``None`` the ``Site`` key maps to ``None`` (the
    missing-key error path).
    """
    return {"Sites": {"Site": sites}}


def make_health_advice_entry(**overrides: Any) -> dict[str, Any]:
    """Build a single ``HealthAdvice`` item."""
    entry: dict[str, Any] = {
        "@Population": "General population",
        "@Advice": "Enjoy your usual outdoor activities.",
    }
    entry.update(overrides)
    return entry


def make_health_advice_payload(
    band: str = "Low",
    lower_index: str = "1",
    upper_index: str = "3",
    advice: Any = None,
) -> dict[str, Any]:
    """Build an index-health-advice payload.

    If ``advice`` is ``None`` a default two-item list is used.
    """
    if advice is None:
        advice = [
            {
                "@Population": "At-risk individuals",
                "@Advice": "Enjoy your usual outdoor activities.",
            },
            {
                "@Population": "General population",
                "@Advice": "Enjoy your usual outdoor activities.",
            },
        ]
    banding: dict[str, Any] = {
        "@AirQualityBand": band,
        "@LowerAirQualityIndex": lower_index,
        "@UpperAirQualityIndex": upper_index,
        "HealthAdvice": advice,
    }
    return {"AirQualityIndexHealthAdvice": {"AirQualityBanding": banding}}


def load_species_fixture() -> dict[str, Any]:
    """Load the realistic species-list fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "species.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_sites_fixture() -> dict[str, Any]:
    """Load the realistic monitoring-sites fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "monitoring_sites.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_health_advice_fixture() -> dict[str, Any]:
    """Load the realistic health-advice fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "health_advice.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_hourly_site_fixture() -> dict[str, Any]:
    """Load the realistic hourly single-site fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "hourly_site.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_daily_site_fixture() -> dict[str, Any]:
    """Load the realistic daily single-site (Latest) fixture (deep-copied)."""
    raw = json.loads((FIXTURES_DIR / "daily_site.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_daily_site_dated_fixture() -> dict[str, Any]:
    """Load the realistic daily single-site (dated) fixture (deep-copied)."""
    raw = json.loads((FIXTURES_DIR / "daily_site_dated.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_daily_authority_fixture() -> dict[str, Any]:
    """Load the realistic daily local-authority (Latest) fixture (deep-copied)."""
    raw = json.loads((FIXTURES_DIR / "daily_authority.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_daily_authority_dated_fixture() -> dict[str, Any]:
    """Load the realistic daily local-authority (dated) fixture (deep-copied)."""
    raw = json.loads((FIXTURES_DIR / "daily_authority_dated.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)


def load_species_code_fixture() -> dict[str, Any]:
    """Load the realistic species-by-code fixture (deep-copied per call)."""
    raw = json.loads((FIXTURES_DIR / "species_code.json").read_text(encoding="utf-8"))
    return copy.deepcopy(raw)
