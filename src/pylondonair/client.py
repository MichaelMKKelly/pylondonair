"""Async client for the London Air (Imperial College London) API.

The client is the single public entry point (one class, one update method) so
that consumers — in particular the Home Assistant integration — can patch a
single symbol in their tests. It is async-first, built on ``aiohttp``, and
accepts an optional injected ``ClientSession`` (Home Assistant passes its
shared session; standalone users may let the client manage one).
"""

from __future__ import annotations

import json
from datetime import datetime
from types import TracebackType
from urllib.parse import quote

import aiohttp

from .const import (
    BASE_URL,
    DEFAULT_GROUP_NAME,
    DEFAULT_TIMEOUT,
    MONTHS,
    __version__,
)
from .errors import LondonAirConnectionError, LondonAirUpdateError
from .models import DailyData, HealthAdvice, LondonAirData, MonitoringSite, SpeciesInfo
from .parser import (
    parse_daily_data,
    parse_health_advice,
    parse_london_air_data,
    parse_monitoring_sites,
    parse_species_list,
)

#: User-Agent identifying this client to the API operator.
USER_AGENT = f"pylondonair/{__version__}"


class LondonAirClient:
    """Async client for the London Air hourly monitoring index feed.

    Args:
        session: Optional ``aiohttp.ClientSession`` to reuse. If ``None`` the
            client creates and owns its own session (created lazily on first
            use) and :meth:`async_close` closes it. If a session is injected
            the caller owns it and :meth:`async_close` is a no-op.
        timeout: Total request timeout in seconds.
        group_name: The API ``GroupName`` parameter (only ``"London"`` exists
            today, but the parameter is documented by the API).
        base_url: Override the API base URL (useful for tests or if the host
            moves again).

    Example:
        >>> import asyncio
        >>> async def main() -> None:
        ...     async with LondonAirClient() as client:
        ...         data = await client.async_update()
        ...         print(data.group_name)
    """

    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        group_name: str = DEFAULT_GROUP_NAME,
        base_url: str = BASE_URL,
    ) -> None:
        self._session = session
        self._owns_session = session is None
        self._timeout = timeout
        self._group_name = group_name
        self._base_url = base_url.rstrip("/")

    @property
    def _client_session(self) -> aiohttp.ClientSession:
        """Return the active session, creating one lazily if the client owns it."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session

    def _url(self) -> str:
        """Return the hourly monitoring index URL for the configured group."""
        return f"{self._base_url}/Hourly/MonitoringIndex/GroupName={self._group_name}/Json"

    def _daily_url(self, date: datetime | None = None) -> str:
        """Return the daily monitoring index URL for the configured group.

        Args:
            date: If ``None``, the Latest endpoint is used. Otherwise the
                dated endpoint, with the date formatted as ``DD Mon YYYY``
                (fixed English month names, URL-encoded).
        """
        if date is None:
            return (
                f"{self._base_url}/Daily/MonitoringIndex/Latest/GroupName={self._group_name}/Json"
            )
        date_str = f"{date.day:02d} {MONTHS[date.month - 1]} {date.year}"
        return (
            f"{self._base_url}/Daily/MonitoringIndex/"
            f"GroupName={self._group_name}/Date={quote(date_str)}/Json"
        )

    def _species_url(self) -> str:
        """Return the species-list URL."""
        return f"{self._base_url}/Information/Species/Json"

    def _monitoring_sites_url(self) -> str:
        """Return the monitoring-sites URL for the configured group."""
        return f"{self._base_url}/Information/MonitoringSites/GroupName={self._group_name}/Json"

    def _health_advice_url(self, index: int) -> str:
        """Return the index-health-advice URL for the given air-quality index."""
        return f"{self._base_url}/Information/IndexHealthAdvice/AirQualityIndex={index}/Json"

    async def _fetch_json(self, url: str) -> dict[str, object]:
        """Fetch a URL and decode its JSON body into a dict.

        Args:
            url: The absolute URL to GET.

        Returns:
            The decoded JSON object (a dict).

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
            LondonAirUpdateError: On a malformed or non-object JSON payload.
        """
        try:
            async with self._client_session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=self._timeout),
                headers={"User-Agent": USER_AGENT},
            ) as response:
                if response.status != 200:
                    raise LondonAirConnectionError(
                        f"London Air API returned HTTP {response.status}"
                    )
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise LondonAirConnectionError(f"Request to London Air API failed: {err}") from err

        try:
            payload = json.loads(text)
        except json.JSONDecodeError as err:
            raise LondonAirUpdateError(f"Invalid JSON from London Air API: {err}") from err
        if not isinstance(payload, dict):
            raise LondonAirUpdateError("London Air API payload is not a JSON object")
        return payload

    async def async_update(self) -> LondonAirData:
        """Fetch and parse the hourly monitoring index.

        Returns:
            The parsed :class:`~pylondonair.models.LondonAirData`.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
            LondonAirUpdateError: On a malformed or structurally invalid
                payload.
        """
        payload = await self._fetch_json(self._url())
        return parse_london_air_data(payload)

    async def async_get_daily(self, date: datetime | None = None) -> DailyData:
        """Fetch and parse the daily monitoring index.

        Args:
            date: If ``None``, the Latest daily index is fetched. Otherwise
                the daily index for the given date (the API's dated
                endpoint). The date is formatted as ``DD Mon YYYY`` with
                fixed English month names.

        Returns:
            The parsed :class:`~pylondonair.models.DailyData`.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
            LondonAirUpdateError: On a malformed or structurally invalid
                payload.

        Note:
            The daily feed is computed server-side and can take tens of
            seconds to respond; consider constructing the client with a
            longer ``timeout`` (e.g. ``LondonAirClient(timeout=60.0)``).
        """
        payload = await self._fetch_json(self._daily_url(date))
        return parse_daily_data(payload)

    async def async_get_species_list(self) -> list[SpeciesInfo]:
        """Fetch and parse the list of commonly monitored species.

        This is reference data (the set of species the API tracks); it does
        not carry a ``@TimeToLive`` and changes rarely.

        Returns:
            The list of :class:`~pylondonair.models.SpeciesInfo`.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
            LondonAirUpdateError: On a malformed or structurally invalid
                payload.
        """
        payload = await self._fetch_json(self._species_url())
        return parse_species_list(payload)

    async def async_get_monitoring_sites(self) -> list[MonitoringSite]:
        """Fetch and parse the monitoring sites for the configured group.

        This is reference data (the set of monitoring sites); it does not
        carry a ``@TimeToLive`` and changes rarely.

        Returns:
            The list of :class:`~pylondonair.models.MonitoringSite`.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
            LondonAirUpdateError: On a malformed or structurally invalid
                payload.
        """
        payload = await self._fetch_json(self._monitoring_sites_url())
        return parse_monitoring_sites(payload)

    async def async_get_health_advice(self, index: int) -> HealthAdvice:
        """Fetch and parse the health advice for an air-quality index.

        Args:
            index: The air-quality index (1-10). The API returns the band and
                health advice for the range containing the index.

        Returns:
            The parsed :class:`~pylondonair.models.HealthAdvice`.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors
                (including an out-of-range index, which the API answers with
                HTTP 400).
            LondonAirUpdateError: On a malformed or structurally invalid
                payload.
        """
        payload = await self._fetch_json(self._health_advice_url(index))
        return parse_health_advice(payload)

    async def async_test_connection(self) -> None:
        """Perform a lightweight connection check (GET + status only).

        This is intended for config-flow ``_test_connection``: it verifies the
        API is reachable and returns 2xx without parsing the payload. The
        coordinator's first refresh validates the payload shape.

        Raises:
            LondonAirConnectionError: On network, timeout, or non-2xx errors.
        """
        try:
            async with self._client_session.get(
                self._url(),
                timeout=aiohttp.ClientTimeout(total=self._timeout),
                headers={"User-Agent": USER_AGENT},
            ) as response:
                if response.status != 200:
                    raise LondonAirConnectionError(
                        f"London Air API returned HTTP {response.status}"
                    )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise LondonAirConnectionError(
                f"Connection test to London Air API failed: {err}"
            ) from err

    async def async_close(self) -> None:
        """Close the session if the client created it.

        Idempotent and safe to call multiple times. A no-op when a session was
        injected (the caller owns it) or when no session was created.
        """
        if self._owns_session and self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None

    async def __aenter__(self) -> LondonAirClient:
        """Enter the async context manager (returns the client)."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Exit the async context manager, closing the owned session."""
        await self.async_close()
