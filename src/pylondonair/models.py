"""Immutable data models for the London Air API.

All models are frozen dataclasses: immutable, hashable, and dependency-free.
Coordinates and the air-quality index are kept as strings exactly as the API
sends them (converting is the consumer's choice).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Pollutant:
    """A single air-quality species measurement at a site.

    Attributes:
        code: ``@SpeciesCode`` (e.g. ``"PM10"``).
        description: ``@SpeciesDescription``.
        quality: ``@AirQualityBand`` (e.g. ``"Low"``).
        index: ``@AirQualityIndex`` (kept as a string, as the API sends it).
        summary: Human-readable ``"<code> is <quality>"`` (template
            compatibility).
        index_source: ``@IndexSource`` (e.g. ``"Trigger"``), or ``None`` if
            the field is absent.
    """

    code: str
    description: str
    quality: str
    index: str
    summary: str
    index_source: str | None = None


@dataclass(frozen=True)
class Site:
    """A monitoring site within a local authority.

    Attributes:
        site_code: ``@SiteCode``.
        site_name: ``@SiteName`` with everything up to the last ``" - "``
            stripped (e.g. ``"Merton - Merton Road"`` -> ``"Merton Road"``).
        site_type: ``@SiteType``.
        latitude: ``@Latitude`` (decimal degrees, kept as a string).
        longitude: ``@Longitude`` (decimal degrees, kept as a string).
        updated: ``@BulletinDate`` parsed to an aware ``Europe/London``
            ``datetime`` (DST handled via ``zoneinfo``).
        pollutants: The site's species, including ``"No data"`` entries
            (marked ``quality == NO_DATA_BAND``); at most one entry per
            species code.
        status: Most common pollutant ``quality`` over species with data, or
            ``NO_SPECIES_DATA`` if no species has data.
        number_of_pollutants: ``len(pollutants)`` (including ``"No data"``
            entries).
        latitude_wgs84: ``@LatitudeWGS84``. **Warning:** despite the name this
            is a projected coordinate in metres, NOT decimal degrees. Use
            :attr:`latitude` for decimal degrees.
        longitude_wgs84: ``@LongitudeWGS84``. **Warning:** projected metres,
            NOT decimal degrees. Use :attr:`longitude` for decimal degrees.
    """

    site_code: str
    site_name: str
    site_type: str
    latitude: str
    longitude: str
    updated: datetime
    pollutants: tuple[Pollutant, ...]
    status: str
    number_of_pollutants: int
    latitude_wgs84: str | None = None
    longitude_wgs84: str | None = None


@dataclass(frozen=True)
class Authority:
    """A London local authority and its monitoring sites.

    Attributes:
        name: ``@LocalAuthorityName``.
        code: ``@LocalAuthorityCode``.
        centre_latitude: ``@LaCentreLatitude`` (decimal degrees, string).
        centre_longitude: ``@LaCentreLongitude`` (decimal degrees, string).
        sites: The authority's monitoring sites.
        status: Most common site ``status`` (excluding the sentinel), or
            ``None`` if the authority has no sites or all sites are sentinel.
        centre_latitude_wgs84: ``@LaCentreLatitudeWGS84``. **Warning:**
            projected metres, NOT decimal degrees. Use :attr:`centre_latitude`
            for decimal degrees.
        centre_longitude_wgs84: ``@LaCentreLongitudeWGS84``. **Warning:**
            projected metres, NOT decimal degrees. Use
            :attr:`centre_longitude` for decimal degrees.
    """

    name: str
    code: str
    centre_latitude: str
    centre_longitude: str
    sites: tuple[Site, ...]
    status: str | None
    centre_latitude_wgs84: str | None = None
    centre_longitude_wgs84: str | None = None


@dataclass(frozen=True)
class LondonAirData:
    """The parsed hourly monitoring index for a group.

    Attributes:
        group_name: ``@GroupName``.
        time_to_live: ``@TimeToLive`` in minutes (a freshness signal).
            Defaults to 60 if the API omits or corrupts the value.
        authorities: All authorities present in the payload, keyed by name.
    """

    group_name: str
    time_to_live: int
    authorities: dict[str, Authority]


@dataclass(frozen=True)
class DailyData:
    """The parsed daily monitoring index for a group.

    Attributes:
        group_name: ``@GroupName``.
        time_to_live: ``@TimeToLive`` in minutes (a freshness signal).
            Defaults to 60 if the API omits or corrupts the value.
        monitoring_index_date: ``@MonitoringIndexDate`` parsed to an aware
            ``Europe/London`` ``datetime``. The API sends this as ISO 8601 for
            the Latest feed (e.g. ``2026-12-31 00:00:00``) and as ``DD Mon
            YYYY`` with a fixed English month name for a dated request (e.g.
            ``01 Jan 2012``); both are normalised here.
        authorities: All authorities present in the payload, keyed by name.
    """

    group_name: str
    time_to_live: int
    monitoring_index_date: datetime
    authorities: dict[str, Authority]


@dataclass(frozen=True)
class SpeciesInfo:
    """A commonly monitored pollutant (reference data).

    Attributes:
        code: ``@SpeciesCode`` (e.g. ``"NO2"``).
        name: ``@SpeciesName`` (e.g. ``"Nitrogen Dioxide"``).
        description: ``@Description``.
        health_effect: ``@HealthEffect``.
        link: ``@Link`` (URL to the species guide page).
    """

    code: str
    name: str
    description: str
    health_effect: str
    link: str


@dataclass(frozen=True)
class MonitoringSite:
    """A monitoring site (reference data).

    Attributes:
        site_code: ``@SiteCode``.
        site_name: ``@SiteName`` (the full name, e.g.
            ``"Barking and Dagenham - North Street"``).
        local_authority_code: ``@LocalAuthorityCode``.
        local_authority_name: ``@LocalAuthorityName``.
        site_type: ``@SiteType`` (e.g. ``"Kerbside"``).
        date_opened: ``@DateOpened`` parsed to an aware ``Europe/London``
            ``datetime``.
        date_closed: ``@DateClosed`` parsed to an aware ``Europe/London``
            ``datetime``, or ``None`` for an open site (the API sends an empty
            string).
        latitude: ``@Latitude`` (decimal degrees, kept as a string), or
            ``None`` if the API sends an empty value.
        longitude: ``@Longitude`` (decimal degrees, kept as a string), or
            ``None`` if the API sends an empty value.
        latitude_wgs84: ``@LatitudeWGS84``. **Warning:** despite the name this
            is a projected coordinate in metres, NOT decimal degrees. Use
            :attr:`latitude` for decimal degrees. ``None`` if empty.
        longitude_wgs84: ``@LongitudeWGS84``. **Warning:** projected metres,
            NOT decimal degrees. Use :attr:`longitude` for decimal degrees.
            ``None`` if empty.
        display_offset_x: ``@DisplayOffsetX``.
        display_offset_y: ``@DisplayOffsetY``.
        data_owner: ``@DataOwner``.
        data_manager: ``@DataManager``.
        site_link: ``@SiteLink``.
    """

    site_code: str
    site_name: str
    local_authority_code: str
    local_authority_name: str
    site_type: str
    date_opened: datetime
    date_closed: datetime | None
    latitude: str | None
    longitude: str | None
    latitude_wgs84: str | None
    longitude_wgs84: str | None
    display_offset_x: str
    display_offset_y: str
    data_owner: str
    data_manager: str
    site_link: str


@dataclass(frozen=True)
class HealthAdviceItem:
    """Health advice for a specific population within a band.

    Attributes:
        population: ``@Population`` (e.g. ``"General population"``).
        advice: ``@Advice``.
    """

    population: str
    advice: str


@dataclass(frozen=True)
class HealthAdvice:
    """Health advice for an air-quality band.

    Attributes:
        band: ``@AirQualityBand`` (e.g. ``"Low"``).
        lower_index: ``@LowerAirQualityIndex`` (inclusive).
        upper_index: ``@UpperAirQualityIndex`` (inclusive).
        advice: The band's advice items, one per population.
    """

    band: str
    lower_index: int
    upper_index: int
    advice: tuple[HealthAdviceItem, ...]
