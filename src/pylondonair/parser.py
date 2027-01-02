"""Pure parsing functions: raw API payload -> typed models (no I/O).

The parser is deliberately pure (no network, no side effects) so it can be
tested hermetically. Structural failures raise :class:`LondonAirUpdateError`;
sparse per-item attributes fall back to lenient defaults (empty string, or
``None`` for the optional WGS84 / index-source fields).

Parsing semantics preserved from the current Home Assistant integration:

- ``LocalAuthority``, ``Site``, and ``Species`` each may be **absent, a single
  object, or a list** — all are normalised to a list.
- ``site_name`` is the substring after the last ``" - "`` in ``@SiteName``.
- Species with ``@AirQualityBand == "No data"`` are included, marked with
  ``quality == NO_DATA_BAND`` and a normalised empty ``index``.
- Species are deduplicated by ``@SpeciesCode`` per site: a later entry with
  data replaces an earlier no-data entry; otherwise the first entry in feed
  order wins.
- Sites are deduplicated by ``@SiteCode`` per authority, and duplicate
  authority names no longer overwrite (first-in-payload order wins).
- A site with no species with data gets the ``NO_SPECIES_DATA`` sentinel.
- Per-site status is the most common band over species with data;
  per-authority status is the most common site status (excluding the
  sentinel). Ties break deterministically by first-in-payload order.
- All authorities in the payload are returned (keyed by name); the library
  does not hard-code any authority list.
- The Hourly SiteCode variant uses a lowercase ``"species"`` key and
  ``@SpeciesName`` (instead of ``"Species"`` / ``@SpeciesDescription``); both
  forms are accepted, canonical first.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from zoneinfo import ZoneInfo

from .const import (
    DEFAULT_TIME_TO_LIVE,
    MONTH_ABBR_TO_NUM,
    NO_DATA_BAND,
    NO_SPECIES_DATA,
)
from .errors import LondonAirUpdateError
from .models import (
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

_LOGGER = logging.getLogger(__name__)

#: Timezone for bulletin dates (Europe/London, DST-aware).
_LONDON_TZ = ZoneInfo("Europe/London")

#: Matches ``DD Mon YYYY`` (e.g. ``01 Jan 2012``), the format the API echoes
#: back for a dated ``@MonitoringIndexDate``.
_DAY_MONTH_YEAR_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})$")


def parse_london_air_data(payload: Mapping[str, object]) -> LondonAirData:
    """Parse a raw API payload into a :class:`LondonAirData` model.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The parsed model.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``HourlyAirQualityIndex``, missing ``LocalAuthority``
            key, or an unparseable ``@BulletinDate``).
    """
    hourly = payload.get("HourlyAirQualityIndex")
    if not isinstance(hourly, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'HourlyAirQualityIndex' (expected a JSON object)"
        )

    group_name = _get_str(hourly, "@GroupName")
    time_to_live = _parse_time_to_live(hourly)

    authorities_raw = hourly.get("LocalAuthority")
    if authorities_raw is None:
        raise LondonAirUpdateError("Missing 'LocalAuthority' key")

    authorities: dict[str, Authority] = {}
    for authority_raw in _as_list(authorities_raw):
        authority = _parse_authority(authority_raw)
        if authority.name in authorities:
            _LOGGER.debug(
                "Duplicate authority %r in feed; keeping the first entry",
                authority.name,
            )
        else:
            authorities[authority.name] = authority

    return LondonAirData(
        group_name=group_name,
        time_to_live=time_to_live,
        authorities=authorities,
    )


def parse_daily_data(payload: Mapping[str, object]) -> DailyData:
    """Parse a raw daily API payload into a :class:`DailyData` model.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The parsed model.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``DailyAirQualityIndex``, missing ``LocalAuthority``
            key, or an unparseable ``@MonitoringIndexDate``).
    """
    daily = payload.get("DailyAirQualityIndex")
    if not isinstance(daily, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'DailyAirQualityIndex' (expected a JSON object)"
        )

    group_name = _get_str(daily, "@GroupName")
    time_to_live = _parse_time_to_live(daily)
    monitoring_index_date = _parse_london_datetime(
        daily.get("@MonitoringIndexDate"), field="@MonitoringIndexDate"
    )

    authorities_raw = daily.get("LocalAuthority")
    if authorities_raw is None:
        raise LondonAirUpdateError("Missing 'LocalAuthority' key")

    authorities: dict[str, Authority] = {}
    for authority_raw in _as_list(authorities_raw):
        authority = _parse_authority(authority_raw)
        if authority.name in authorities:
            _LOGGER.debug(
                "Duplicate authority %r in feed; keeping the first entry",
                authority.name,
            )
        else:
            authorities[authority.name] = authority

    return DailyData(
        group_name=group_name,
        time_to_live=time_to_live,
        monitoring_index_date=monitoring_index_date,
        authorities=authorities,
    )


def parse_species_list(payload: Mapping[str, object]) -> list[SpeciesInfo]:
    """Parse a raw species-list payload into a list of :class:`SpeciesInfo`.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The list of commonly monitored species.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``AirQualitySpecies``, a missing ``Species`` key, or
            a non-object species entry).
    """
    root = payload.get("AirQualitySpecies")
    if not isinstance(root, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'AirQualitySpecies' (expected a JSON object)"
        )

    species_raw = root.get("Species")
    if species_raw is None:
        raise LondonAirUpdateError("Missing 'Species' key")

    species: list[SpeciesInfo] = []
    seen_codes: set[str] = set()
    for item in _as_list(species_raw):
        if not isinstance(item, Mapping):
            raise LondonAirUpdateError(f"Species entry is not a JSON object: {type(item).__name__}")
        info = _parse_species_info(item)
        if info.code in seen_codes:
            _LOGGER.debug(
                "Duplicate species %r in reference list; keeping the first entry",
                info.code,
            )
            continue
        seen_codes.add(info.code)
        species.append(info)
    return species


def parse_species(payload: Mapping[str, object]) -> SpeciesInfo:
    """Parse a raw single-species payload into a :class:`SpeciesInfo` model.

    This is the parser for the species-by-code endpoint
    (``/Information/Species/SpeciesCode={code}/Json``), which returns a single
    species object rather than a list.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The parsed :class:`~pylondonair.models.SpeciesInfo`.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``AirQualitySpecies``, or a missing or non-object
            ``Species``).
    """
    root = payload.get("AirQualitySpecies")
    if not isinstance(root, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'AirQualitySpecies' (expected a JSON object)"
        )

    species_raw = root.get("Species")
    if not isinstance(species_raw, Mapping):
        raise LondonAirUpdateError("Missing or invalid 'Species' (expected a single JSON object)")
    return _parse_species_info(species_raw)


def parse_monitoring_sites(payload: Mapping[str, object]) -> list[MonitoringSite]:
    """Parse a raw monitoring-sites payload into a list of
    :class:`MonitoringSite`.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The list of monitoring sites.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``Sites``, a missing ``Site`` key, a non-object site
            entry, or an unparseable ``@DateOpened``/``@DateClosed``).
    """
    root = payload.get("Sites")
    if not isinstance(root, Mapping):
        raise LondonAirUpdateError("Missing or invalid 'Sites' (expected a JSON object)")

    sites_raw = root.get("Site")
    if sites_raw is None:
        raise LondonAirUpdateError("Missing 'Site' key")

    sites: list[MonitoringSite] = []
    for item in _as_list(sites_raw):
        if not isinstance(item, Mapping):
            raise LondonAirUpdateError(f"Site entry is not a JSON object: {type(item).__name__}")
        date_closed_raw = _get_str(item, "@DateClosed")
        sites.append(
            MonitoringSite(
                site_code=_get_str(item, "@SiteCode"),
                site_name=_get_str(item, "@SiteName"),
                local_authority_code=_get_str(item, "@LocalAuthorityCode"),
                local_authority_name=_get_str(item, "@LocalAuthorityName"),
                site_type=_get_str(item, "@SiteType"),
                date_opened=_parse_london_datetime(item.get("@DateOpened"), field="@DateOpened"),
                date_closed=(
                    _parse_london_datetime(item.get("@DateClosed"), field="@DateClosed")
                    if date_closed_raw
                    else None
                ),
                latitude=_optional_empty_str(item, "@Latitude"),
                longitude=_optional_empty_str(item, "@Longitude"),
                latitude_wgs84=_optional_empty_str(item, "@LatitudeWGS84"),
                longitude_wgs84=_optional_empty_str(item, "@LongitudeWGS84"),
                display_offset_x=_get_str(item, "@DisplayOffsetX"),
                display_offset_y=_get_str(item, "@DisplayOffsetY"),
                data_owner=_get_str(item, "@DataOwner"),
                data_manager=_get_str(item, "@DataManager"),
                site_link=_get_str(item, "@SiteLink"),
            )
        )
    return sites


def parse_health_advice(payload: Mapping[str, object]) -> HealthAdvice:
    """Parse a raw index-health-advice payload into a :class:`HealthAdvice`.

    Args:
        payload: The decoded JSON payload (a JSON object).

    Returns:
        The parsed health advice for the band.

    Raises:
        LondonAirUpdateError: If the payload is structurally invalid (missing
            or non-object ``AirQualityIndexHealthAdvice``/``AirQualityBanding``,
            an unparseable ``@LowerAirQualityIndex``/``@UpperAirQualityIndex``,
            a missing ``HealthAdvice`` key, or a non-object advice entry).
    """
    root = payload.get("AirQualityIndexHealthAdvice")
    if not isinstance(root, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'AirQualityIndexHealthAdvice' (expected a JSON object)"
        )

    banding = root.get("AirQualityBanding")
    if not isinstance(banding, Mapping):
        raise LondonAirUpdateError(
            "Missing or invalid 'AirQualityBanding' (expected a JSON object)"
        )

    band = _get_str(banding, "@AirQualityBand")
    lower_raw = banding.get("@LowerAirQualityIndex")
    upper_raw = banding.get("@UpperAirQualityIndex")
    lower_index = _to_int(lower_raw)
    upper_index = _to_int(upper_raw)
    if lower_index is None:
        raise LondonAirUpdateError(f"Unparseable '@LowerAirQualityIndex': {lower_raw!r}")
    if upper_index is None:
        raise LondonAirUpdateError(f"Unparseable '@UpperAirQualityIndex': {upper_raw!r}")

    advice_raw = banding.get("HealthAdvice")
    if advice_raw is None:
        raise LondonAirUpdateError("Missing 'HealthAdvice' key")

    advice: list[HealthAdviceItem] = []
    for item in _as_list(advice_raw):
        if not isinstance(item, Mapping):
            raise LondonAirUpdateError(
                f"HealthAdvice entry is not a JSON object: {type(item).__name__}"
            )
        advice.append(
            HealthAdviceItem(
                population=_get_str(item, "@Population"),
                advice=_get_str(item, "@Advice"),
            )
        )

    return HealthAdvice(
        band=band,
        lower_index=lower_index,
        upper_index=upper_index,
        advice=tuple(advice),
    )


def _parse_authority(raw: object) -> Authority:
    """Parse a single ``LocalAuthority`` entry."""
    if not isinstance(raw, Mapping):
        raise LondonAirUpdateError(
            f"LocalAuthority entry is not a JSON object: {type(raw).__name__}"
        )
    name = _get_str(raw, "@LocalAuthorityName")
    code = _get_str(raw, "@LocalAuthorityCode")
    centre_latitude = _get_str(raw, "@LaCentreLatitude")
    centre_longitude = _get_str(raw, "@LaCentreLongitude")
    centre_latitude_wgs84 = _optional_str(raw, "@LaCentreLatitudeWGS84")
    centre_longitude_wgs84 = _optional_str(raw, "@LaCentreLongitudeWGS84")

    sites_by_code: dict[str, Site] = {}
    for site_raw in _as_list(raw.get("Site")):
        site = _parse_site(site_raw)
        existing = sites_by_code.get(site.site_code)
        if existing is None:
            sites_by_code[site.site_code] = site
        else:
            _LOGGER.debug(
                "Duplicate site %r for authority %r in feed; keeping the first entry",
                site.site_code,
                name,
            )
    sites = tuple(sites_by_code.values())
    status = _authority_status(sites)

    return Authority(
        name=name,
        code=code,
        centre_latitude=centre_latitude,
        centre_longitude=centre_longitude,
        sites=sites,
        status=status,
        centre_latitude_wgs84=centre_latitude_wgs84,
        centre_longitude_wgs84=centre_longitude_wgs84,
    )


def _parse_site(raw: object) -> Site:
    """Parse a single ``Site`` entry."""
    if not isinstance(raw, Mapping):
        raise LondonAirUpdateError(f"Site entry is not a JSON object: {type(raw).__name__}")
    site_code = _get_str(raw, "@SiteCode")
    site_name = _derive_site_name(_get_str(raw, "@SiteName"))
    site_type = _get_str(raw, "@SiteType")
    latitude = _get_str(raw, "@Latitude")
    longitude = _get_str(raw, "@Longitude")
    latitude_wgs84 = _optional_str(raw, "@LatitudeWGS84")
    longitude_wgs84 = _optional_str(raw, "@LongitudeWGS84")
    updated = _parse_london_datetime(raw.get("@BulletinDate"))

    # The Hourly SiteCode variant uses a lowercase ``"species"`` key; the
    # canonical feeds use ``"Species"``. Accept both, preferring the canonical
    # key.
    species_raw = raw.get("Species")
    if species_raw is None:
        species_raw = raw.get("species")
    pollutants = _parse_species(species_raw, site_code)
    status = _site_status(pollutants)

    return Site(
        site_code=site_code,
        site_name=site_name,
        site_type=site_type,
        latitude=latitude,
        longitude=longitude,
        updated=updated,
        pollutants=pollutants,
        status=status,
        number_of_pollutants=len(pollutants),
        latitude_wgs84=latitude_wgs84,
        longitude_wgs84=longitude_wgs84,
    )


def _parse_species(raw: object, site_code: str) -> tuple[Pollutant, ...]:
    """Parse the ``Species`` field, including ``"No data"`` bands.

    At most one entry per ``@SpeciesCode`` is emitted: a later entry with data
    replaces an earlier no-data entry; otherwise the first entry in feed order
    wins. A ``logging.debug`` message is emitted when a duplicate is dropped.
    """
    by_code: dict[str, Pollutant] = {}
    for species_raw in _as_list(raw):
        if not isinstance(species_raw, Mapping):
            raise LondonAirUpdateError(
                f"Species entry is not a JSON object: {type(species_raw).__name__}"
            )
        band = _get_str(species_raw, "@AirQualityBand")
        code = _get_str(species_raw, "@SpeciesCode")
        # The Hourly SiteCode variant uses ``@SpeciesName`` instead of
        # ``@SpeciesDescription``; fall back to it when the canonical key is
        # absent.
        description = _get_str(species_raw, "@SpeciesDescription")
        if not description:
            description = _get_str(species_raw, "@SpeciesName")
        # The API is inconsistent about the index for no-data species ("" in
        # the daily feed, "0" in the hourly feed); normalise to "".
        index = "" if band == NO_DATA_BAND else _get_str(species_raw, "@AirQualityIndex")
        index_source = _optional_str(species_raw, "@IndexSource")
        pollutant = Pollutant(
            code=code,
            description=description,
            quality=band,
            index=index,
            summary=f"{code} is {band}",
            index_source=index_source,
        )
        existing = by_code.get(code)
        if existing is None:
            by_code[code] = pollutant
            continue
        # Prefer the entry with data over an earlier no-data entry; otherwise
        # the first entry in feed order wins.
        replace = band != NO_DATA_BAND and existing.quality == NO_DATA_BAND
        _LOGGER.debug(
            "Duplicate species %r for site %r in feed; keeping the %s entry",
            code,
            site_code,
            "later (with data)" if replace else "first",
        )
        if replace:
            by_code[code] = pollutant
    return tuple(by_code.values())


def _parse_species_info(item: Mapping[str, object]) -> SpeciesInfo:
    """Parse a single species-list entry into a :class:`SpeciesInfo`."""
    return SpeciesInfo(
        code=_get_str(item, "@SpeciesCode"),
        name=_get_str(item, "@SpeciesName"),
        description=_get_str(item, "@Description"),
        health_effect=_get_str(item, "@HealthEffect"),
        link=_get_str(item, "@Link"),
    )


def _derive_site_name(full_name: str) -> str:
    """Return the substring after the last ``" - "`` (or the whole string)."""
    if " - " in full_name:
        return full_name.rsplit(" - ", 1)[1]
    return full_name


def _parse_london_datetime(raw: object, field: str = "@BulletinDate") -> datetime:
    """Parse a London Air datetime attribute into an aware ``Europe/London``
    datetime.

    Handles the two formats the API uses:

    - ISO 8601, e.g. ``2026-12-31 00:00:00`` (``@BulletinDate`` and the
      Latest feed's ``@MonitoringIndexDate``).
    - ``DD Mon YYYY`` with a fixed English month name, e.g. ``01 Jan 2012``
      (a dated request's ``@MonitoringIndexDate``).

    Args:
        raw: The raw attribute value.
        field: The attribute name, used only in error messages.

    Raises:
        LondonAirUpdateError: If the value is missing, not a string, or
            unparseable in either format.
    """
    if not isinstance(raw, str) or not raw:
        raise LondonAirUpdateError(f"Missing or invalid {field}: {raw!r}")
    naive = _try_parse_iso(raw)
    if naive is None:
        naive = _try_parse_day_month_year(raw)
    if naive is None:
        raise LondonAirUpdateError(f"Unparseable {field}: {raw!r}")
    return naive.replace(tzinfo=_LONDON_TZ)


def _try_parse_iso(raw: str) -> datetime | None:
    """Parse an ISO 8601 datetime, or ``None`` if it does not match."""
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def _try_parse_day_month_year(raw: str) -> datetime | None:
    """Parse a ``DD Mon YYYY`` datetime (fixed English month), or ``None``."""
    match = _DAY_MONTH_YEAR_RE.match(raw)
    if match is None:
        return None
    day, month_abbr, year = match.groups()
    month = MONTH_ABBR_TO_NUM.get(month_abbr)
    if month is None:
        return None
    try:
        return datetime(int(year), month, int(day))
    except ValueError:
        return None


def _parse_time_to_live(hourly: Mapping[str, object]) -> int:
    """Parse ``@TimeToLive`` (minutes), defaulting to 60 if missing/non-numeric.

    A ``logging.warning`` is emitted when the fallback is used.
    """
    raw = hourly.get("@TimeToLive")
    ttl = _to_int(raw)
    if ttl is None:
        _LOGGER.warning(
            "@TimeToLive is missing or non-numeric (%r); defaulting to %d minutes",
            raw,
            DEFAULT_TIME_TO_LIVE,
        )
        return DEFAULT_TIME_TO_LIVE
    return ttl


def _to_int(value: object) -> int | None:
    """Convert a value to ``int``, returning ``None`` if not possible."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _as_list(value: object) -> list[object]:
    """Normalise an absent/dict/list value to a list.

    Raises:
        LondonAirUpdateError: If the value is present but neither a dict nor a
            list.
    """
    if value is None:
        return []
    if isinstance(value, Mapping):
        return [value]
    if isinstance(value, list):
        return value
    raise LondonAirUpdateError(f"Expected a JSON object or array, got {type(value).__name__}")


def _get_str(raw: Mapping[str, object], key: str) -> str:
    """Return a string attribute, defaulting to ``""`` if absent.

    Non-string values are converted with ``str()`` (lenient where the API is
    merely sparse).
    """
    value = raw.get(key)
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def _optional_str(raw: Mapping[str, object], key: str) -> str | None:
    """Return a string attribute, or ``None`` if absent.

    Non-string values are converted with ``str()`` (lenient).
    """
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _optional_empty_str(raw: Mapping[str, object], key: str) -> str | None:
    """Return a string attribute, or ``None`` if absent or empty.

    Unlike :func:`_optional_str`, an empty string is also treated as absent
    (``None``). Non-string values are converted with ``str()`` (lenient).
    """
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        return value or None
    return str(value)


def _site_status(pollutants: tuple[Pollutant, ...]) -> str:
    """Return the site status: most common quality with data, or the sentinel.

    ``NO_DATA_BAND`` entries are excluded from the vote so that a site whose
    species all lack a reading still reports ``NO_SPECIES_DATA``.
    """
    bands = [pollutant.quality for pollutant in pollutants if pollutant.quality != NO_DATA_BAND]
    if not bands:
        return NO_SPECIES_DATA
    return _most_common(bands)


def _authority_status(sites: tuple[Site, ...]) -> str | None:
    """Return the authority status: most common site status, else ``None``.

    The ``NO_SPECIES_DATA`` sentinel is excluded from the aggregation.
    """
    statuses = [site.status for site in sites if site.status != NO_SPECIES_DATA]
    if not statuses:
        return None
    return _most_common(statuses)


def _most_common(values: list[str]) -> str:
    """Return the most common value; ties break by first-in-list order.

    The sequence must be non-empty (guaranteed by the callers).
    """
    return Counter(values).most_common(1)[0][0]
