# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.0] - 2027-01-02

### Added

- No-data species are now included in `Site.pollutants` (marked
  `quality == NO_DATA_BAND`); `NO_DATA_BAND` is exported from the package
  root.

### Changed

- `Site.pollutants` is deduplicated by species code (with-data entry
  preferred, first-in-feed-order wins ties); `Site.number_of_pollutants`
  now counts no-data entries; no-data `index` is normalised to `""`.
- Sites are deduplicated by code within an authority; duplicate authority
  names no longer overwrite; duplicate species codes in the reference list
  collapse.

## [0.4.0] - 2027-01-02

### Added

- Scoped (single-site / single-authority / single-species) queries:
  - `LondonAirClient.async_update_site(site_code)`: fetches and parses the
    hourly monitoring index for a single site.
  - `LondonAirClient.async_get_daily_site(site_code, date=None)`: fetches and
    parses the daily monitoring index for a single site. `date=None` uses the
    Latest endpoint; a `datetime` uses the dated endpoint.
  - `LondonAirClient.async_get_daily_authority(local_authority_code,
    date=None)`: fetches and parses the daily monitoring index for a single
    local authority. `local_authority_code` is the API's numeric
    `LocalAuthorityId` (e.g. `"24"` for Merton).
  - `LondonAirClient.async_get_species(code)`: fetches and parses a single
    species by its code.
- `parse_species(payload)`: parses the species-by-code payload into a single
  `SpeciesInfo`.

### Notes

- Scoped results carry an empty `group_name` (`""`): the API does not echo a
  `@GroupName` for scoped endpoints.
- Error behaviour for an unknown code:
  - The hourly single-site and species-by-code endpoints return HTTP 200 with
    a `null` body, surfaced as `LondonAirUpdateError`.
  - The daily single-site and single-authority endpoints return HTTP 400
    (also for a date with no data), surfaced as
    `LondonAirConnectionError`.
- The Hourly single-site endpoint uses a lowercase `"species"` key and
  `@SpeciesName` (instead of `"Species"` / `@SpeciesDescription`); the parser
  handles both.
- The daily scoped endpoints are computed server-side and can take tens of
  seconds to respond; construct the client with a longer `timeout`
  (e.g. `LondonAirClient(timeout=60.0)`).
- This release is additive and non-breaking; the existing group-wide feed
  APIs are unchanged.

## [0.3.0] - 2027-01-01

### Added

- Information (reference) feeds:
  - `SpeciesInfo` model (frozen dataclass): `code`, `name`, `description`,
    `health_effect`, `link`.
  - `MonitoringSite` model (frozen dataclass): `site_code`, `site_name`,
    `local_authority_code`, `local_authority_name`, `site_type`,
    `date_opened` (aware `Europe/London` `datetime`), `date_closed` (aware
    `datetime`, `None` for an open site), `latitude` / `longitude` /
    `latitude_wgs84` / `longitude_wgs84` (`str | None`; empty API values are
    normalised to `None`), `display_offset_x`, `display_offset_y`,
    `data_owner`, `data_manager`, `site_link`.
  - `HealthAdvice` model (frozen dataclass): `band`, `lower_index`,
    `upper_index`, `advice` (tuple of `HealthAdviceItem`).
  - `HealthAdviceItem` model (frozen dataclass): `population`, `advice`.
  - `LondonAirClient.async_get_species_list()`: fetches and parses the
    commonly monitored species.
  - `LondonAirClient.async_get_monitoring_sites()`: fetches and parses the
    monitoring sites for the configured group.
  - `LondonAirClient.async_get_health_advice(index)`: fetches and parses the
    health advice for the band containing the given air-quality index
    (1-10).
  - All four models are exported from the package root.

### Notes

- The information feeds are reference data: they carry no `@TimeToLive` and
  change rarely. Consider caching the results.
- The API's "all bands" health-advice endpoint
  (`/Information/IndexHealthAdvice/Json`) is broken server-side (HTTP 400);
  only the per-index endpoint is supported. An index outside the 1-10 range
  also yields HTTP 400, surfaced as `LondonAirConnectionError`.
- The health-advice feed's band strings use a different capitalisation from
  the bulletin feeds (`"Very High"` vs `"Very high"`); each feed's exact
  strings are preserved.
- This release is additive and non-breaking; the hourly and daily feed APIs
  are unchanged.

## [0.2.0] - 2027-01-01

### Added

- Daily monitoring index feed support:
  - `DailyData` model (frozen dataclass): `group_name`, `time_to_live`,
    `monitoring_index_date` (aware `Europe/London` `datetime`), and
    `authorities` (dict keyed by authority name).
  - `LondonAirClient.async_get_daily(date=None)`: fetches and parses the daily
    feed. `date=None` uses the Latest endpoint; a `datetime` uses the dated
    endpoint (formatted as `DD Mon YYYY` with fixed English month names).
  - `DailyData` is exported from the package root.
- Dual-format date parsing: `@MonitoringIndexDate` (and `@BulletinDate`) are
  now parsed from both ISO 8601 (e.g. `2026-12-31 00:00:00`) and
  `DD Mon YYYY` (e.g. `01 Jan 2012`) — the two formats the API uses for the
  Latest and dated daily endpoints respectively.

### Notes

- The daily feed is computed server-side and can take tens of seconds to
  respond; the default 10-second timeout is usually too short for the live
  daily endpoint. Construct the client with a longer `timeout`
  (e.g. `LondonAirClient(timeout=60.0)`).
- This release is additive and non-breaking; the hourly feed API is unchanged.

## [0.1.1] - 2026-10-23

### Changed

- The client no longer logs a warning before raising
  `LondonAirConnectionError`; it now only raises. Consumers are the single
  source of error log output. Exception types are unchanged.
- `async_test_connection()` now raises with the message
  "Connection test to London Air API failed: …" (was "Request to …").

## [0.1.0] - 2026-10-20

### Added

- Initial release.
- `LondonAirClient`: async-first client for the London Air (Imperial College
  London) **hourly monitoring index** feed, built on `aiohttp`.
- Typed, immutable data models: `LondonAirData`, `Authority`, `Site`,
  `Pollutant` (frozen dataclasses).
- Dedicated exception hierarchy: `LondonAirError`, `LondonAirConnectionError`,
  `LondonAirUpdateError`.
- Optional injected `aiohttp.ClientSession` with a self-managed default,
  lazy session creation, idempotent `async_close()`, and `async with` support.
- `async_test_connection()` for lightweight config-flow connection checks.
- Library-computed per-site / per-authority `status` (most-common band,
  deterministic first-in-payload-order tie-break) and the `NO_SPECIES_DATA`
  sentinel.
- Full type hints with a `py.typed` marker; Python 3.12+ (3.14 supported).
