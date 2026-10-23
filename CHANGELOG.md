# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
