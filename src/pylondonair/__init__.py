"""pylondonair — async client for the London Air (Imperial College London) API.

This package fetches and parses the London Air hourly and daily monitoring
index feeds, plus the reference information feeds (commonly monitored
species, monitoring sites, and per-band health advice), into typed, immutable
data models. It is async-first (built on ``aiohttp``), fully standalone (no
``homeassistant`` imports), and ships a ``py.typed`` marker for static type
checkers.
"""

from __future__ import annotations

from .client import LondonAirClient
from .const import NO_DATA_BAND, NO_SPECIES_DATA, __version__
from .errors import LondonAirConnectionError, LondonAirError, LondonAirUpdateError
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

__all__ = [
    "NO_DATA_BAND",
    "NO_SPECIES_DATA",
    "Authority",
    "DailyData",
    "HealthAdvice",
    "HealthAdviceItem",
    "LondonAirClient",
    "LondonAirConnectionError",
    "LondonAirData",
    "LondonAirError",
    "LondonAirUpdateError",
    "MonitoringSite",
    "Pollutant",
    "Site",
    "SpeciesInfo",
    "__version__",
]
