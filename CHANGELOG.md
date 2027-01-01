# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
