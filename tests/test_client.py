"""Tests for the async client.

The network is mocked by injecting a lightweight :class:`FakeSession` through
the client's session-injection seam. This keeps the tests hermetic (no live
network) and avoids depending on ``aioresponses``, which is incompatible with
modern ``aiohttp`` (>= 3.13) because it constructs ``ClientResponse`` directly.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
import pytest

from pylondonair import LondonAirClient
from pylondonair.const import BASE_URL, DEFAULT_TIMEOUT
from pylondonair.errors import LondonAirConnectionError, LondonAirUpdateError
from pylondonair.models import (
    DailyData,
    HealthAdvice,
    LondonAirData,
    MonitoringSite,
    SpeciesInfo,
)

URL = f"{BASE_URL}/Hourly/MonitoringIndex/GroupName=London/Json"
DAILY_URL = f"{BASE_URL}/Daily/MonitoringIndex/Latest/GroupName=London/Json"
DAILY_DATED_URL = f"{BASE_URL}/Daily/MonitoringIndex/GroupName=London/Date=01%20Jan%202012/Json"
SPECIES_URL = f"{BASE_URL}/Information/Species/Json"
SITES_URL = f"{BASE_URL}/Information/MonitoringSites/GroupName=London/Json"
HEALTH_ADVICE_URL = f"{BASE_URL}/Information/IndexHealthAdvice/AirQualityIndex=5/Json"
HOURLY_SITE_URL = f"{BASE_URL}/Hourly/MonitoringIndex/SiteCode=ME2/Json"
DAILY_SITE_LATEST_URL = f"{BASE_URL}/Daily/MonitoringIndex/Latest/SiteCode=ME2/Json"
DAILY_SITE_DATED_URL = f"{BASE_URL}/Daily/MonitoringIndex/SiteCode=ME2/Date=01%20Jan%202012/Json"
DAILY_AUTHORITY_LATEST_URL = f"{BASE_URL}/Daily/MonitoringIndex/Latest/LocalAuthorityId=24/Json"
DAILY_AUTHORITY_DATED_URL = (
    f"{BASE_URL}/Daily/MonitoringIndex/LocalAuthorityId=24/Date=01%20Jan%202012/Json"
)
SPECIES_CODE_URL = f"{BASE_URL}/Information/Species/SpeciesCode=NO2/Json"
_LONDON_TZ = ZoneInfo("Europe/London")


class FakeResponse:
    """A minimal stand-in for ``aiohttp.ClientResponse``."""

    def __init__(self, status: int = 200, body: str = "") -> None:
        self.status = status
        self._body = body

    async def text(self) -> str:
        return self._body


class _ResponseContext:
    """Async context manager yielding a :class:`FakeResponse`."""

    def __init__(self, response: FakeResponse) -> None:
        self._response = response

    async def __aenter__(self) -> FakeResponse:
        return self._response

    async def __aexit__(self, *exc_info: object) -> bool:
        return False


class FakeSession:
    """A minimal stand-in for ``aiohttp.ClientSession``.

    Records each request and returns a canned response or raises a canned
    exception, so the client's request and error-mapping logic can be tested
    without a real network.
    """

    def __init__(
        self,
        response: FakeResponse | None = None,
        exception: BaseException | None = None,
    ) -> None:
        self._response = response or FakeResponse()
        self._exception = exception
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.closed = False

    def get(self, url: str, **kwargs: Any) -> _ResponseContext:
        self.requests.append((url, kwargs))
        if self._exception is not None:
            raise self._exception
        return _ResponseContext(self._response)

    async def close(self) -> None:
        self.closed = True


def _body(payload: dict[str, Any]) -> str:
    return json.dumps(payload)


def _client_log_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Return log records emitted by the ``pylondonair.client`` logger."""
    return [record for record in caplog.records if record.name == "pylondonair.client"]


class TestAsyncUpdate:
    async def test_success(self, payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session)
        data = await client.async_update()
        assert data.group_name == "London"
        assert data.time_to_live == 38
        assert "Merton" in data.authorities
        assert session.requests[0][0] == URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_update()

    async def test_http_500(self) -> None:
        session = FakeSession(response=FakeResponse(500, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="500"):
            await client.async_update()

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_update()

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_update()

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_update()

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_update()

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="HourlyAirQualityIndex"):
            await client.async_update()


class TestAsyncGetDaily:
    async def test_success_latest(self, daily_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily()
        assert isinstance(data, DailyData)
        assert data.group_name == "London"
        assert data.time_to_live == 57
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert session.requests[0][0] == DAILY_URL

    async def test_success_dated(self, daily_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily(date=datetime(2012, 1, 1))
        assert isinstance(data, DailyData)
        assert session.requests[0][0] == DAILY_DATED_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_get_daily()

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily()

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily()

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_daily()

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_daily()

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="DailyAirQualityIndex"):
            await client.async_get_daily()

    async def test_user_agent(self, daily_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session)
        await client.async_get_daily()
        headers = session.requests[0][1]["headers"]
        assert headers["User-Agent"].startswith("pylondonair/")

    async def test_default_timeout(self, daily_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session)
        await client.async_get_daily()
        timeout = session.requests[0][1]["timeout"]
        assert timeout.total == DEFAULT_TIMEOUT

    async def test_base_url_override(self, daily_payload: dict[str, Any]) -> None:
        custom_base = "http://localhost:8080/AirQuality"
        custom_url = f"{custom_base}/Daily/MonitoringIndex/Latest/GroupName=London/Json"
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session, base_url=custom_base)
        await client.async_get_daily()
        assert session.requests[0][0] == custom_url

    async def test_group_name_override(self, daily_payload: dict[str, Any]) -> None:
        custom_url = f"{BASE_URL}/Daily/MonitoringIndex/Latest/GroupName=Bristol/Json"
        session = FakeSession(response=FakeResponse(200, _body(daily_payload)))
        client = LondonAirClient(session=session, group_name="Bristol")
        await client.async_get_daily()
        assert session.requests[0][0] == custom_url


class TestAsyncGetSpeciesList:
    async def test_success(self, species_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(species_payload)))
        client = LondonAirClient(session=session)
        species = await client.async_get_species_list()
        assert len(species) == 6
        assert all(isinstance(s, SpeciesInfo) for s in species)
        assert [s.code for s in species] == ["CO", "NO2", "O3", "PM10", "PM25", "SO2"]
        assert session.requests[0][0] == SPECIES_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_get_species_list()

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_species_list()

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_species_list()

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_species_list()

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_species_list()

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="AirQualitySpecies"):
            await client.async_get_species_list()


class TestAsyncGetMonitoringSites:
    async def test_success(self, sites_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(sites_payload)))
        client = LondonAirClient(session=session)
        sites = await client.async_get_monitoring_sites()
        assert len(sites) == 10
        assert all(isinstance(s, MonitoringSite) for s in sites)
        assert sites[0].site_code == "BG1"
        assert session.requests[0][0] == SITES_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_get_monitoring_sites()

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_monitoring_sites()

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_monitoring_sites()

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_monitoring_sites()

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_monitoring_sites()

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Sites"):
            await client.async_get_monitoring_sites()

    async def test_group_name_override(self, sites_payload: dict[str, Any]) -> None:
        custom_url = f"{BASE_URL}/Information/MonitoringSites/GroupName=Bristol/Json"
        session = FakeSession(response=FakeResponse(200, _body(sites_payload)))
        client = LondonAirClient(session=session, group_name="Bristol")
        await client.async_get_monitoring_sites()
        assert session.requests[0][0] == custom_url


class TestAsyncGetHealthAdvice:
    async def test_success(self, health_advice_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(health_advice_payload)))
        client = LondonAirClient(session=session)
        advice = await client.async_get_health_advice(5)
        assert isinstance(advice, HealthAdvice)
        assert advice.band == "Low"
        assert advice.lower_index == 1
        assert advice.upper_index == 3
        assert session.requests[0][0] == HEALTH_ADVICE_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_get_health_advice(5)

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_health_advice(5)

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_health_advice(5)

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_health_advice(5)

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_health_advice(5)

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="AirQualityIndexHealthAdvice"):
            await client.async_get_health_advice(5)


class TestAsyncUpdateSite:
    async def test_success(self, hourly_site_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(hourly_site_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_update_site("ME2")
        assert isinstance(data, LondonAirData)
        assert data.group_name == ""
        assert data.time_to_live == 59
        assert set(data.authorities) == {"Merton"}
        me2 = data.authorities["Merton"].sites[0]
        assert me2.site_code == "ME2"
        assert me2.number_of_pollutants == 3
        assert [p.code for p in me2.pollutants] == ["NO2", "PM10", "PM25"]
        assert session.requests[0][0] == HOURLY_SITE_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_update_site("ME2")

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_update_site("ME2")

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_update_site("ME2")

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_update_site("ME2")

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_update_site("ME2")

    async def test_null_payload(self) -> None:
        # An unknown site code returns HTTP 200 with a `null` body.
        session = FakeSession(response=FakeResponse(200, "null"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_update_site("INVALID")

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="HourlyAirQualityIndex"):
            await client.async_update_site("ME2")


class TestAsyncGetDailySite:
    async def test_success_latest(self, daily_site_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_site_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily_site("ME2")
        assert isinstance(data, DailyData)
        assert data.group_name == ""
        assert data.time_to_live == 59
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert set(data.authorities) == {"Merton"}
        me2 = data.authorities["Merton"].sites[0]
        assert me2.site_code == "ME2"
        assert me2.number_of_pollutants == 3
        assert session.requests[0][0] == DAILY_SITE_LATEST_URL

    async def test_success_dated(self, daily_site_dated_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_site_dated_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily_site("ME2", date=datetime(2012, 1, 1))
        assert isinstance(data, DailyData)
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert session.requests[0][0] == DAILY_SITE_DATED_URL

    async def test_http_400(self) -> None:
        # An unknown site code (or a date with no data) returns HTTP 400.
        session = FakeSession(response=FakeResponse(400, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="400"):
            await client.async_get_daily_site("INVALID")

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily_site("ME2")

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily_site("ME2")

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_daily_site("ME2")

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_daily_site("ME2")

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="DailyAirQualityIndex"):
            await client.async_get_daily_site("ME2")


class TestAsyncGetDailyAuthority:
    async def test_success_latest(self, daily_authority_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_authority_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily_authority("24")
        assert isinstance(data, DailyData)
        assert data.group_name == ""
        assert set(data.authorities) == {"Merton"}
        assert [s.site_code for s in data.authorities["Merton"].sites] == [
            "ME2",
            "ME9",
            "MEA",
            "MEB",
        ]
        assert session.requests[0][0] == DAILY_AUTHORITY_LATEST_URL

    async def test_success_dated(self, daily_authority_dated_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(daily_authority_dated_payload)))
        client = LondonAirClient(session=session)
        data = await client.async_get_daily_authority("24", date=datetime(2012, 1, 1))
        assert isinstance(data, DailyData)
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert session.requests[0][0] == DAILY_AUTHORITY_DATED_URL

    async def test_http_400(self) -> None:
        # An unknown authority code (or a date with no data) returns HTTP 400.
        session = FakeSession(response=FakeResponse(400, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="400"):
            await client.async_get_daily_authority("INVALID")

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily_authority("24")

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_daily_authority("24")

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_daily_authority("24")

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_daily_authority("24")

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="DailyAirQualityIndex"):
            await client.async_get_daily_authority("24")


class TestAsyncGetSpecies:
    async def test_success(self, species_code_payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(species_code_payload)))
        client = LondonAirClient(session=session)
        species = await client.async_get_species("NO2")
        assert isinstance(species, SpeciesInfo)
        assert species.code == "NO2"
        assert species.name == "Nitrogen Dioxide"
        assert species.description
        assert species.health_effect
        assert species.link.startswith("http")
        assert session.requests[0][0] == SPECIES_CODE_URL

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError, match="404"):
            await client.async_get_species("NO2")

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_species("NO2")

    async def test_timeout(self) -> None:
        session = FakeSession(exception=TimeoutError())
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_get_species("NO2")

    async def test_invalid_json(self) -> None:
        session = FakeSession(response=FakeResponse(200, "{not valid json"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="Invalid JSON"):
            await client.async_get_species("NO2")

    async def test_payload_not_dict(self) -> None:
        session = FakeSession(response=FakeResponse(200, "[1, 2, 3]"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="not a JSON object"):
            await client.async_get_species("NO2")

    async def test_null_species(self) -> None:
        # An unknown species code returns HTTP 200 with a `null`
        # AirQualitySpecies.
        session = FakeSession(response=FakeResponse(200, _body({"AirQualitySpecies": None})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="AirQualitySpecies"):
            await client.async_get_species("INVALID")

    async def test_parse_failure(self) -> None:
        session = FakeSession(response=FakeResponse(200, _body({"not-the-right-shape": True})))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirUpdateError, match="AirQualitySpecies"):
            await client.async_get_species("NO2")


class TestAsyncTestConnection:
    async def test_success(self, payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session)
        await client.async_test_connection()  # should not raise

    async def test_http_404(self) -> None:
        session = FakeSession(response=FakeResponse(404, ""))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_test_connection()

    async def test_connector_error(self) -> None:
        session = FakeSession(exception=aiohttp.ClientError("boom"))
        client = LondonAirClient(session=session)
        with pytest.raises(LondonAirConnectionError):
            await client.async_test_connection()


class TestErrorPathLogging:
    """The client must not log on the error path (contract: raise, don't log)."""

    async def test_http_error_no_client_logging(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG):
            session = FakeSession(response=FakeResponse(404, ""))
            client = LondonAirClient(session=session)
            with pytest.raises(LondonAirConnectionError):
                await client.async_update()
        assert _client_log_records(caplog) == []

    async def test_connector_error_no_client_logging(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG):
            session = FakeSession(exception=aiohttp.ClientError("boom"))
            client = LondonAirClient(session=session)
            with pytest.raises(LondonAirConnectionError):
                await client.async_update()
        assert _client_log_records(caplog) == []

    async def test_update_error_no_client_logging(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.DEBUG):
            session = FakeSession(response=FakeResponse(200, "{not valid json"))
            client = LondonAirClient(session=session)
            with pytest.raises(LondonAirUpdateError):
                await client.async_update()
        assert _client_log_records(caplog) == []


class TestAsyncClose:
    async def test_close_owned_session(self) -> None:
        client = LondonAirClient()
        session = client._client_session  # triggers creation of a real session
        assert isinstance(session, aiohttp.ClientSession)
        assert not session.closed
        await client.async_close()
        assert session.closed
        assert client._session is None

    async def test_close_injected_session_noop(self) -> None:
        async with aiohttp.ClientSession() as injected:
            client = LondonAirClient(session=injected)
            await client.async_close()  # must not close the injected session
            assert not injected.closed

    async def test_close_idempotent(self) -> None:
        client = LondonAirClient()
        session = client._client_session
        await client.async_close()
        await client.async_close()  # second call is a no-op, must not raise
        assert session.closed


class TestContextManager:
    async def test_async_with(self) -> None:
        async with LondonAirClient() as client:
            session = client._client_session
            assert not session.closed
        assert session.closed  # closed on context exit


class TestConfiguration:
    async def test_user_agent(self, payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session)
        await client.async_update()
        headers = session.requests[0][1]["headers"]
        assert headers["User-Agent"].startswith("pylondonair/")

    async def test_default_timeout(self, payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session)
        await client.async_update()
        timeout = session.requests[0][1]["timeout"]
        assert timeout.total == DEFAULT_TIMEOUT

    async def test_custom_timeout(self, payload: dict[str, Any]) -> None:
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session, timeout=5.0)
        await client.async_update()
        timeout = session.requests[0][1]["timeout"]
        assert timeout.total == 5.0

    async def test_base_url_override(self, payload: dict[str, Any]) -> None:
        custom_base = "http://localhost:8080/AirQuality"
        custom_url = f"{custom_base}/Hourly/MonitoringIndex/GroupName=London/Json"
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session, base_url=custom_base)
        data = await client.async_update()
        assert session.requests[0][0] == custom_url
        assert data.group_name == "London"

    async def test_group_name_override(self, payload: dict[str, Any]) -> None:
        custom_url = f"{BASE_URL}/Hourly/MonitoringIndex/GroupName=Bristol/Json"
        session = FakeSession(response=FakeResponse(200, _body(payload)))
        client = LondonAirClient(session=session, group_name="Bristol")
        await client.async_update()
        assert session.requests[0][0] == custom_url
