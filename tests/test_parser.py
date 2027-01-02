"""Tests for the pure parsing functions (no network)."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from pylondonair.const import DEFAULT_TIME_TO_LIVE, NO_DATA_BAND, NO_SPECIES_DATA
from pylondonair.errors import LondonAirUpdateError
from pylondonair.models import (
    DailyData,
    HealthAdvice,
    HealthAdviceItem,
    LondonAirData,
    MonitoringSite,
    Pollutant,
    Site,
    SpeciesInfo,
)
from pylondonair.parser import (
    _as_list,
    _authority_status,
    _derive_site_name,
    _get_str,
    _most_common,
    _optional_empty_str,
    _optional_str,
    _parse_london_datetime,
    _parse_time_to_live,
    _site_status,
    _to_int,
    parse_daily_data,
    parse_health_advice,
    parse_london_air_data,
    parse_monitoring_sites,
    parse_species,
    parse_species_list,
)
from tests.payloads import (
    load_daily_authority_dated_fixture,
    load_daily_authority_fixture,
    load_daily_fixture,
    load_daily_site_dated_fixture,
    load_daily_site_fixture,
    load_hourly_site_fixture,
    load_species_code_fixture,
    make_authority,
    make_daily_payload,
    make_health_advice_entry,
    make_health_advice_payload,
    make_payload,
    make_site,
    make_site_entry,
    make_sites_payload,
    make_species,
    make_species_entry,
    make_species_payload,
)

_LONDON_TZ = ZoneInfo("Europe/London")


def make_site_model(status: str, pollutants: tuple[Pollutant, ...] = ()) -> Site:
    """Build a :class:`Site` model for status-aggregation tests."""
    return Site(
        site_code="c",
        site_name="n",
        site_type="t",
        latitude="lat",
        longitude="lon",
        updated=datetime(2017, 8, 3, 3, 0, 0, tzinfo=_LONDON_TZ),
        pollutants=pollutants,
        status=status,
        number_of_pollutants=len(pollutants),
    )


class TestParseLondonAirData:
    def test_full_payload(self, payload: dict[str, Any]) -> None:
        data = parse_london_air_data(payload)
        assert isinstance(data, LondonAirData)
        assert data.group_name == "London"
        assert data.time_to_live == 38
        assert set(data.authorities) == {"Merton", "Sutton"}

        merton = data.authorities["Merton"]
        assert merton.code == "24"
        assert merton.centre_latitude == "51.415672"
        assert merton.centre_longitude == "-0.191814"
        assert merton.centre_latitude_wgs84 == "6695153.285882"
        assert merton.centre_longitude_wgs84 == "-21352.636807"
        assert len(merton.sites) == 2
        assert merton.status == "Low"

        me2 = merton.sites[0]
        assert me2.site_code == "ME2"
        assert me2.site_name == "Merton Road"
        assert me2.site_type == "Roadside"
        assert me2.latitude == "51.4161384794862"
        assert me2.longitude == "-0.192230805042824"
        assert me2.latitude_wgs84 == "6695236.54926"
        assert me2.longitude_wgs84 == "-21399.0353321"
        assert me2.number_of_pollutants == 2
        assert me2.status == "Low"  # Low/Moderate tie -> first in payload order
        assert [p.code for p in me2.pollutants] == ["PM10", "NO2"]
        assert me2.pollutants[0].summary == "PM10 is Low"
        assert me2.pollutants[0].index_source == "Trigger"
        assert me2.updated == datetime(2017, 8, 3, 3, 0, 0, tzinfo=_LONDON_TZ)

        me1 = merton.sites[1]
        assert me1.site_name == "Central"
        assert me1.number_of_pollutants == 1
        assert me1.status == "Low"
        assert me1.latitude_wgs84 is None  # absent in fixture
        assert me1.longitude_wgs84 is None

        sutton = data.authorities["Sutton"]
        assert sutton.code == "25"
        assert sutton.centre_latitude_wgs84 is None  # absent in fixture
        assert sutton.status == "Very high"
        su1 = sutton.sites[0]
        assert su1.site_name == "High Street"
        assert su1.number_of_pollutants == 3  # includes the "No data" O3
        assert [p.code for p in su1.pollutants] == ["PM10", "NO2", "O3"]
        o3 = su1.pollutants[2]
        assert o3.quality == NO_DATA_BAND
        assert o3.index == ""  # the fixture's "0" is normalised to ""
        assert o3.summary == "O3 is No data"

    def test_hourly_site_fixture(self) -> None:
        # The Hourly SiteCode variant uses a lowercase "species" key and
        # @SpeciesName (instead of "Species" / @SpeciesDescription). This
        # fixture guards that the parser extracts the pollutants correctly.
        data = parse_london_air_data(load_hourly_site_fixture())
        assert isinstance(data, LondonAirData)
        assert data.group_name == ""  # no @GroupName in the scoped payload
        assert data.time_to_live == 59
        assert set(data.authorities) == {"Merton"}

        merton = data.authorities["Merton"]
        assert merton.code == "24"
        assert len(merton.sites) == 1
        me2 = merton.sites[0]
        assert me2.site_code == "ME2"
        assert me2.site_name == "Merton Road"
        assert me2.number_of_pollutants == 3
        assert [p.code for p in me2.pollutants] == ["NO2", "PM10", "PM25"]
        # Descriptions come from @SpeciesName (the quirk fallback).
        assert me2.pollutants[0].description == "Nitrogen Dioxide"
        assert me2.pollutants[0].summary == "NO2 is Low"
        assert me2.status == "Low"
        assert me2.updated == datetime(2027, 1, 2, 4, 0, 0, tzinfo=_LONDON_TZ)

    def test_missing_hourly_index(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="HourlyAirQualityIndex"):
            parse_london_air_data({})

    def test_hourly_index_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="HourlyAirQualityIndex"):
            parse_london_air_data({"HourlyAirQualityIndex": []})

    def test_missing_local_authority(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="LocalAuthority"):
            parse_london_air_data(make_payload(None))

    def test_local_authority_as_single_dict(self) -> None:
        authority = make_authority("Solo", sites=make_site(species=make_species()))
        data = parse_london_air_data(make_payload(authority))
        assert set(data.authorities) == {"Solo"}

    def test_local_authority_invalid_type(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="object or array"):
            parse_london_air_data(make_payload("not-a-list"))

    def test_authority_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="LocalAuthority entry"):
            parse_london_air_data(make_payload(["not-a-dict"]))

    def test_site_not_dict(self) -> None:
        authority = make_authority("Test", sites=["not-a-dict"])
        with pytest.raises(LondonAirUpdateError, match="Site entry"):
            parse_london_air_data(make_payload(authority))

    def test_species_not_dict(self) -> None:
        site = make_site(species=["not-a-dict"])
        authority = make_authority("Test", sites=site)
        with pytest.raises(LondonAirUpdateError, match="Species entry"):
            parse_london_air_data(make_payload(authority))

    def test_site_absent(self) -> None:
        authority = make_authority("Test", sites=None)
        data = parse_london_air_data(make_payload(authority))
        assert data.authorities["Test"].sites == ()
        assert data.authorities["Test"].status is None

    def test_species_absent(self) -> None:
        site = make_site(species=None)
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        site_model = data.authorities["Test"].sites[0]
        assert site_model.pollutants == ()
        assert site_model.status == NO_SPECIES_DATA
        assert site_model.number_of_pollutants == 0

    def test_index_source_absent(self) -> None:
        site = make_site(species=make_species(index_source=None))
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        assert data.authorities["Test"].sites[0].pollutants[0].index_source is None

    def test_custom_group_name(self) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        data = parse_london_air_data(make_payload(authority, group_name="Bristol"))
        assert data.group_name == "Bristol"

    def test_authority_wgs84_absent(self) -> None:
        authority = make_authority(
            "Test", sites=make_site(species=make_species()), include_wgs84=False
        )
        data = parse_london_air_data(make_payload(authority))
        auth = data.authorities["Test"]
        assert auth.centre_latitude_wgs84 is None
        assert auth.centre_longitude_wgs84 is None


class TestParseDailyData:
    def test_full_payload(self) -> None:
        data = parse_daily_data(load_daily_fixture())
        assert isinstance(data, DailyData)
        assert data.group_name == "London"
        assert data.time_to_live == 57
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert set(data.authorities) == {
            "Barking and Dagenham",
            "Kensington and Chelsea",
            "Bexley",
        }

        # Authority with no sites.
        barking = data.authorities["Barking and Dagenham"]
        assert barking.sites == ()
        assert barking.status is None

        # Single-object Site with a single-object Species and empty WGS84.
        kensington = data.authorities["Kensington and Chelsea"]
        assert len(kensington.sites) == 1
        gt1 = kensington.sites[0]
        assert gt1.site_name == "Station Walk"
        assert gt1.latitude_wgs84 == ""
        assert gt1.longitude_wgs84 == ""
        assert gt1.number_of_pollutants == 1
        assert gt1.status == "Low"
        assert gt1.pollutants[0].code == "NO2"
        assert gt1.updated == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)

        # Array Site: one site with empty WGS84 and a duplicate O3 (the
        # no-data entry is deduped in favour of the with-data entry), one
        # site with present WGS84.
        bexley = data.authorities["Bexley"]
        assert len(bexley.sites) == 2
        assert bexley.status == "Low"
        bq7 = bexley.sites[0]
        assert bq7.site_name == "Belvedere West"
        assert bq7.latitude_wgs84 == ""
        assert bq7.number_of_pollutants == 4  # duplicate O3 deduped
        assert [p.code for p in bq7.pollutants] == ["NO2", "O3", "PM10", "PM25"]
        o3 = bq7.pollutants[1]
        assert o3.quality == "Low"  # the with-data entry wins the dedup
        assert o3.index == "3"
        bq9 = bexley.sites[1]
        assert bq9.site_name == "Slade Green FIDAS"
        assert bq9.latitude_wgs84 == "6704140.10457"
        assert bq9.number_of_pollutants == 2

    def test_daily_site_fixture(self) -> None:
        # Daily single-site (Latest): single-object LocalAuthority and Site,
        # no @GroupName, ISO @MonitoringIndexDate.
        data = parse_daily_data(load_daily_site_fixture())
        assert isinstance(data, DailyData)
        assert data.group_name == ""
        assert data.time_to_live == 59
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert set(data.authorities) == {"Merton"}
        merton = data.authorities["Merton"]
        assert len(merton.sites) == 1
        me2 = merton.sites[0]
        assert me2.site_code == "ME2"
        assert me2.number_of_pollutants == 3
        assert [p.code for p in me2.pollutants] == ["NO2", "PM10", "PM25"]

    def test_daily_site_dated_fixture(self) -> None:
        # Dated single-site: @MonitoringIndexDate echoed as "DD Mon YYYY".
        data = parse_daily_data(load_daily_site_dated_fixture())
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert set(data.authorities) == {"Merton"}
        assert len(data.authorities["Merton"].sites) == 1

    def test_daily_authority_fixture(self) -> None:
        # Daily local-authority (Latest): single authority, multiple sites.
        data = parse_daily_data(load_daily_authority_fixture())
        assert data.group_name == ""
        assert set(data.authorities) == {"Merton"}
        merton = data.authorities["Merton"]
        assert [s.site_code for s in merton.sites] == ["ME2", "ME9", "MEA", "MEB"]

    def test_daily_authority_dated_fixture(self) -> None:
        # Dated local-authority: @MonitoringIndexDate echoed as "DD Mon YYYY".
        data = parse_daily_data(load_daily_authority_dated_fixture())
        assert data.monitoring_index_date == datetime(2026, 12, 31, tzinfo=_LONDON_TZ)
        assert set(data.authorities) == {"Merton"}
        assert [s.site_code for s in data.authorities["Merton"].sites] == [
            "ME2",
            "ME9",
            "MEA",
            "MEB",
        ]

    def test_missing_daily_index(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="DailyAirQualityIndex"):
            parse_daily_data({})

    def test_daily_index_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="DailyAirQualityIndex"):
            parse_daily_data({"DailyAirQualityIndex": []})

    def test_missing_local_authority(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="LocalAuthority"):
            parse_daily_data(make_daily_payload(None))

    def test_missing_monitoring_index_date(self) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        with pytest.raises(LondonAirUpdateError, match="MonitoringIndexDate"):
            parse_daily_data(make_daily_payload(authority, monitoring_index_date=None))

    def test_unparseable_monitoring_index_date(self) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        with pytest.raises(LondonAirUpdateError, match="MonitoringIndexDate"):
            parse_daily_data(make_daily_payload(authority, monitoring_index_date="not-a-date"))

    def test_day_month_year_monitoring_index_date(self) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        data = parse_daily_data(make_daily_payload(authority, monitoring_index_date="01 Jan 2012"))
        assert data.monitoring_index_date == datetime(2012, 1, 1, tzinfo=_LONDON_TZ)

    def test_ttl_fallback(self, caplog: pytest.LogCaptureFixture) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        with caplog.at_level(logging.WARNING):
            data = parse_daily_data(make_daily_payload(authority, time_to_live=None))
        assert data.time_to_live == DEFAULT_TIME_TO_LIVE
        assert "TimeToLive" in caplog.text

    def test_single_object_authority(self) -> None:
        authority = make_authority("Solo", sites=make_site(species=make_species()))
        data = parse_daily_data(make_daily_payload(authority))
        assert set(data.authorities) == {"Solo"}

    def test_custom_group_name(self) -> None:
        authority = make_authority("Test", sites=make_site(species=make_species()))
        data = parse_daily_data(make_daily_payload(authority, group_name="Bristol"))
        assert data.group_name == "Bristol"


class TestDeriveSiteName:
    def test_with_separator(self) -> None:
        assert _derive_site_name("Merton - Merton Road") == "Merton Road"

    def test_without_separator(self) -> None:
        assert _derive_site_name("JustAName") == "JustAName"

    def test_multiple_separators(self) -> None:
        assert _derive_site_name("A - B - C") == "C"


class TestParseLondonDatetime:
    def test_valid_iso(self) -> None:
        result = _parse_london_datetime("2017-08-03 03:00:00")
        assert result == datetime(2017, 8, 3, 3, 0, 0, tzinfo=_LONDON_TZ)
        assert result.utcoffset() is not None

    def test_valid_day_month_year(self) -> None:
        result = _parse_london_datetime("01 Jan 2012")
        assert result == datetime(2012, 1, 1, tzinfo=_LONDON_TZ)
        assert result.utcoffset() is not None

    def test_missing(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="BulletinDate"):
            _parse_london_datetime(None)

    def test_empty_string(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="BulletinDate"):
            _parse_london_datetime("")

    def test_non_string(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="BulletinDate"):
            _parse_london_datetime(12345)

    def test_unparseable(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Unparseable"):
            _parse_london_datetime("not-a-date")

    def test_day_month_year_invalid_month(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Unparseable"):
            _parse_london_datetime("01 Foo 2012")

    def test_day_month_year_invalid_date(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Unparseable"):
            _parse_london_datetime("31 Feb 2012")

    def test_custom_field_name(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="MonitoringIndexDate"):
            _parse_london_datetime(None, field="@MonitoringIndexDate")


class TestParseTimeToLive:
    def test_numeric_string(self) -> None:
        assert _parse_time_to_live({"@TimeToLive": "38"}) == 38

    def test_int(self) -> None:
        assert _parse_time_to_live({"@TimeToLive": 38}) == 38

    def test_missing(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.WARNING):
            result = _parse_time_to_live({})
        assert result == DEFAULT_TIME_TO_LIVE
        assert "TimeToLive" in caplog.text

    def test_non_numeric(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.WARNING):
            result = _parse_time_to_live({"@TimeToLive": "abc"})
        assert result == DEFAULT_TIME_TO_LIVE
        assert "TimeToLive" in caplog.text

    def test_bool(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.WARNING):
            result = _parse_time_to_live({"@TimeToLive": True})
        assert result == DEFAULT_TIME_TO_LIVE


class TestToInt:
    def test_int(self) -> None:
        assert _to_int(38) == 38

    def test_bool(self) -> None:
        assert _to_int(True) is None

    def test_numeric_string(self) -> None:
        assert _to_int("38") == 38

    def test_non_numeric_string(self) -> None:
        assert _to_int("abc") is None

    def test_float(self) -> None:
        assert _to_int(38.5) is None

    def test_none(self) -> None:
        assert _to_int(None) is None


class TestAsList:
    def test_none(self) -> None:
        assert _as_list(None) == []

    def test_dict(self) -> None:
        value = {"a": 1}
        assert _as_list(value) == [value]

    def test_list(self) -> None:
        value = [1, 2]
        assert _as_list(value) == value

    def test_invalid(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="object or array"):
            _as_list("not-a-list")


class TestGetStr:
    def test_string(self) -> None:
        assert _get_str({"k": "v"}, "k") == "v"

    def test_missing(self) -> None:
        assert _get_str({}, "k") == ""

    def test_none_value(self) -> None:
        assert _get_str({"k": None}, "k") == ""

    def test_non_string(self) -> None:
        assert _get_str({"k": 42}, "k") == "42"


class TestOptionalStr:
    def test_string(self) -> None:
        assert _optional_str({"k": "v"}, "k") == "v"

    def test_missing(self) -> None:
        assert _optional_str({}, "k") is None

    def test_none_value(self) -> None:
        assert _optional_str({"k": None}, "k") is None

    def test_non_string(self) -> None:
        assert _optional_str({"k": 42}, "k") == "42"


class TestSiteStatus:
    def test_empty(self) -> None:
        assert _site_status(()) == NO_SPECIES_DATA

    def test_most_common(self) -> None:
        pollutants = (
            Pollutant("A", "a", "Low", "1", "A is Low"),
            Pollutant("B", "b", "Moderate", "2", "B is Moderate"),
            Pollutant("C", "c", "Low", "3", "C is Low"),
        )
        assert _site_status(pollutants) == "Low"

    def test_tie_first_in_order(self) -> None:
        pollutants = (
            Pollutant("A", "a", "Moderate", "1", "A is Moderate"),
            Pollutant("B", "b", "Low", "2", "B is Low"),
        )
        assert _site_status(pollutants) == "Moderate"

    def test_no_data_excluded_from_vote(self) -> None:
        pollutants = (
            Pollutant("A", "a", NO_DATA_BAND, "", "A is No data"),
            Pollutant("B", "b", NO_DATA_BAND, "", "B is No data"),
            Pollutant("C", "c", "Low", "1", "C is Low"),
        )
        assert _site_status(pollutants) == "Low"

    def test_all_no_data(self) -> None:
        pollutants = (
            Pollutant("A", "a", NO_DATA_BAND, "", "A is No data"),
            Pollutant("B", "b", NO_DATA_BAND, "", "B is No data"),
        )
        assert _site_status(pollutants) == NO_SPECIES_DATA


class TestAuthorityStatus:
    def test_no_sites(self) -> None:
        assert _authority_status(()) is None

    def test_all_sentinel(self) -> None:
        sites = (make_site_model(NO_SPECIES_DATA),)
        assert _authority_status(sites) is None

    def test_mixed_excludes_sentinel(self) -> None:
        sites = (
            make_site_model("Low"),
            make_site_model("Moderate"),
            make_site_model("Low"),
            make_site_model(NO_SPECIES_DATA),
        )
        assert _authority_status(sites) == "Low"


class TestMostCommon:
    def test_clear_winner(self) -> None:
        assert _most_common(["a", "b", "a"]) == "a"

    def test_tie_first(self) -> None:
        assert _most_common(["b", "a"]) == "b"

    def test_single(self) -> None:
        assert _most_common(["x"]) == "x"


class TestNoDataSpecies:
    def test_no_data_included_with_normalised_index(self) -> None:
        # The hourly feed sends "0" as the no-data index; it is normalised to "".
        site = make_site(species=make_species(code="O3", band=NO_DATA_BAND, index="0"))
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        pollutants = data.authorities["Test"].sites[0].pollutants
        assert len(pollutants) == 1
        assert pollutants[0].code == "O3"
        assert pollutants[0].quality == NO_DATA_BAND
        assert pollutants[0].index == ""
        assert pollutants[0].summary == "O3 is No data"

    def test_no_data_empty_index_stays_empty(self) -> None:
        # The daily feed sends "" as the no-data index; it stays "".
        site = make_site(species=make_species(code="O3", band=NO_DATA_BAND, index=""))
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        assert data.authorities["Test"].sites[0].pollutants[0].index == ""

    def test_all_no_data_site(self) -> None:
        site = make_site(
            species=[
                make_species(code="O3", band=NO_DATA_BAND, index="0"),
                make_species(code="NO2", band=NO_DATA_BAND, index="0"),
            ]
        )
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        site_model = data.authorities["Test"].sites[0]
        assert len(site_model.pollutants) == 2
        assert site_model.number_of_pollutants == 2
        assert site_model.status == NO_SPECIES_DATA


class TestSpeciesDedup:
    def test_no_data_first_with_data_later_wins(self, caplog: pytest.LogCaptureFixture) -> None:
        site = make_site(
            species=[
                make_species(code="O3", band=NO_DATA_BAND, index="0"),
                make_species(code="O3", band="Low", index="3"),
            ]
        )
        authority = make_authority("Test", sites=site)
        with caplog.at_level(logging.DEBUG):
            data = parse_london_air_data(make_payload(authority))
        pollutants = data.authorities["Test"].sites[0].pollutants
        assert [p.code for p in pollutants] == ["O3"]
        assert pollutants[0].quality == "Low"
        assert pollutants[0].index == "3"
        assert "Duplicate species" in caplog.text

    def test_with_data_first_no_data_later_keeps_first(self) -> None:
        site = make_site(
            species=[
                make_species(code="O3", band="Low", index="3"),
                make_species(code="O3", band=NO_DATA_BAND, index="0"),
            ]
        )
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        pollutants = data.authorities["Test"].sites[0].pollutants
        assert [p.code for p in pollutants] == ["O3"]
        assert pollutants[0].quality == "Low"
        assert pollutants[0].index == "3"

    def test_data_data_tie_keeps_first(self) -> None:
        site = make_site(
            species=[
                make_species(code="O3", band="Low", index="3"),
                make_species(code="O3", band="Moderate", index="4"),
            ]
        )
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        pollutants = data.authorities["Test"].sites[0].pollutants
        assert [p.code for p in pollutants] == ["O3"]
        assert pollutants[0].quality == "Low"
        assert pollutants[0].index == "3"

    def test_no_data_no_data_tie_keeps_first(self) -> None:
        site = make_site(
            species=[
                make_species(code="O3", band=NO_DATA_BAND, index="0"),
                make_species(code="O3", band=NO_DATA_BAND, index=""),
            ]
        )
        authority = make_authority("Test", sites=site)
        data = parse_london_air_data(make_payload(authority))
        pollutants = data.authorities["Test"].sites[0].pollutants
        assert [p.code for p in pollutants] == ["O3"]
        assert pollutants[0].quality == NO_DATA_BAND
        assert pollutants[0].index == ""


class TestSiteDedup:
    def test_duplicate_site_codes_collapse_first_wins(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        first = make_site(site_name="Test - First", species=make_species(code="PM10"))
        second = make_site(site_name="Test - Second", species=make_species(code="NO2"))
        authority = make_authority("Test", sites=[first, second])
        with caplog.at_level(logging.DEBUG):
            data = parse_london_air_data(make_payload(authority))
        sites = data.authorities["Test"].sites
        assert len(sites) == 1
        assert sites[0].site_name == "First"
        assert [p.code for p in sites[0].pollutants] == ["PM10"]
        assert "Duplicate site" in caplog.text


class TestAuthorityDedup:
    def test_duplicate_authority_names_first_wins(self, caplog: pytest.LogCaptureFixture) -> None:
        first = make_authority("Test", sites=make_site(species=make_species(code="PM10")))
        second = make_authority("Test", sites=make_site(species=make_species(code="NO2")))
        with caplog.at_level(logging.DEBUG):
            data = parse_london_air_data(make_payload([first, second]))
        assert set(data.authorities) == {"Test"}
        assert [p.code for p in data.authorities["Test"].sites[0].pollutants] == ["PM10"]
        assert "Duplicate authority" in caplog.text

    def test_duplicate_authority_names_daily_first_wins(self) -> None:
        first = make_authority("Test", sites=make_site(species=make_species(code="PM10")))
        second = make_authority("Test", sites=make_site(species=make_species(code="NO2")))
        data = parse_daily_data(make_daily_payload([first, second]))
        assert set(data.authorities) == {"Test"}
        assert [p.code for p in data.authorities["Test"].sites[0].pollutants] == ["PM10"]


class TestParseSpeciesList:
    def test_full_payload(self, species_payload: dict[str, Any]) -> None:
        species = parse_species_list(species_payload)
        assert len(species) == 6
        assert all(isinstance(s, SpeciesInfo) for s in species)
        assert [s.code for s in species] == ["CO", "NO2", "O3", "PM10", "PM25", "SO2"]
        first = species[0]
        assert first.code == "CO"
        assert first.name == "Carbon Monoxide"
        assert first.description
        assert first.health_effect
        assert first.link.startswith("http")

    def test_single_object(self) -> None:
        # A single species object (not a list) is normalised to a list.
        species = parse_species_list(make_species_payload(make_species_entry()))
        assert len(species) == 1
        assert species[0].code == "NO2"
        assert species[0].name == "Nitrogen Dioxide"

    def test_duplicate_codes_collapse_first_wins(self, caplog: pytest.LogCaptureFixture) -> None:
        first = make_species_entry()
        second = make_species_entry(**{"@SpeciesName": "Different Name"})
        with caplog.at_level(logging.DEBUG):
            species = parse_species_list(make_species_payload([first, second]))
        assert len(species) == 1
        assert species[0].code == "NO2"
        assert species[0].name == "Nitrogen Dioxide"  # first entry wins
        assert "Duplicate species" in caplog.text

    def test_empty_list(self) -> None:
        assert parse_species_list(make_species_payload([])) == []

    def test_missing_root(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualitySpecies'"):
            parse_species_list({})

    def test_root_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualitySpecies'"):
            parse_species_list({"AirQualitySpecies": []})

    def test_missing_species_key(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing 'Species' key"):
            parse_species_list(make_species_payload(None))

    def test_species_not_object(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Species entry is not a JSON object"):
            parse_species_list(make_species_payload(["not-a-dict"]))


class TestParseSpecies:
    def test_full_payload(self) -> None:
        # The species-by-code endpoint returns a single species object.
        species = parse_species(load_species_code_fixture())
        assert isinstance(species, SpeciesInfo)
        assert species.code == "NO2"
        assert species.name == "Nitrogen Dioxide"
        assert species.description
        assert species.health_effect
        assert species.link.startswith("http")

    def test_missing_root(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualitySpecies'"):
            parse_species({})

    def test_root_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualitySpecies'"):
            parse_species({"AirQualitySpecies": []})

    def test_missing_species_key(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'Species'"):
            parse_species({"AirQualitySpecies": {}})

    def test_species_not_object(self) -> None:
        # A list (rather than a single object) is rejected for by-code.
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'Species'"):
            parse_species({"AirQualitySpecies": {"Species": []}})


class TestParseMonitoringSites:
    def test_full_payload(self, sites_payload: dict[str, Any]) -> None:
        sites = parse_monitoring_sites(sites_payload)
        assert len(sites) == 10
        assert all(isinstance(s, MonitoringSite) for s in sites)
        assert [s.site_code for s in sites] == [
            "BG1",
            "BG3",
            "BN2",
            "BX4",
            "BX7",
            "WA3",
            "ME5",
            "BQ1",
            "BX2",
            "BT8",
        ]

        bg1 = sites[0]
        assert bg1.site_code == "BG1"
        assert bg1.site_name == "Barking and Dagenham - Rush Green"
        assert bg1.local_authority_code == "1"
        assert bg1.local_authority_name == "Barking and Dagenham"
        assert bg1.site_type == "Suburban"
        assert bg1.date_opened == datetime(1999, 11, 2, tzinfo=_LONDON_TZ)
        assert bg1.date_closed is None  # open site
        assert bg1.latitude == "51.563752"
        assert bg1.longitude == "0.177891"
        assert bg1.latitude_wgs84 == "6721627.34498"
        assert bg1.longitude_wgs84 == "19802.7355367"
        assert bg1.display_offset_x == "0"
        assert bg1.display_offset_y == "0"
        assert bg1.data_owner == "Barking and Dagenham"
        assert bg1.data_manager == "King's College London"
        assert bg1.site_link.startswith("http")

        # ME5: empty lat/lon and empty WGS84 -> None.
        me5 = sites[6]
        assert me5.site_code == "ME5"
        assert me5.latitude is None
        assert me5.longitude is None
        assert me5.latitude_wgs84 is None
        assert me5.longitude_wgs84 is None

        # BQ1: empty WGS84 (has lat/lon) -> None.
        bq1 = sites[7]
        assert bq1.site_code == "BQ1"
        assert bq1.latitude is not None
        assert bq1.latitude_wgs84 is None
        assert bq1.longitude_wgs84 is None

        # A closed site has a parsed, aware date_closed.
        bg3 = sites[1]
        assert bg3.date_closed is not None
        assert bg3.date_closed.tzinfo is not None

    def test_single_object(self) -> None:
        sites = parse_monitoring_sites(make_sites_payload(make_site_entry()))
        assert len(sites) == 1
        assert sites[0].site_code == "BG1"

    def test_empty_list(self) -> None:
        assert parse_monitoring_sites(make_sites_payload([])) == []

    def test_missing_root(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'Sites'"):
            parse_monitoring_sites({})

    def test_root_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'Sites'"):
            parse_monitoring_sites({"Sites": []})

    def test_missing_site_key(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing 'Site' key"):
            parse_monitoring_sites(make_sites_payload(None))

    def test_site_not_object(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Site entry is not a JSON object"):
            parse_monitoring_sites(make_sites_payload(["not-a-dict"]))

    def test_unparseable_date_opened(self) -> None:
        entry = make_site_entry(**{"@DateOpened": "not-a-date"})
        with pytest.raises(LondonAirUpdateError, match="@DateOpened"):
            parse_monitoring_sites(make_sites_payload(entry))

    def test_closed_site_date(self) -> None:
        entry = make_site_entry(**{"@DateClosed": "2020-01-15 00:00:00"})
        sites = parse_monitoring_sites(make_sites_payload(entry))
        assert sites[0].date_closed == datetime(2020, 1, 15, tzinfo=_LONDON_TZ)

    def test_non_string_coordinate(self) -> None:
        entry = make_site_entry(**{"@Latitude": 51.5})
        sites = parse_monitoring_sites(make_sites_payload(entry))
        assert sites[0].latitude == "51.5"


class TestParseHealthAdvice:
    def test_full_payload(self, health_advice_payload: dict[str, Any]) -> None:
        advice = parse_health_advice(health_advice_payload)
        assert isinstance(advice, HealthAdvice)
        assert advice.band == "Low"
        assert advice.lower_index == 1
        assert advice.upper_index == 3
        assert len(advice.advice) == 2
        assert all(isinstance(item, HealthAdviceItem) for item in advice.advice)
        assert advice.advice[0].population == "At-risk individuals"
        assert advice.advice[0].advice == "Enjoy your usual outdoor activities."
        assert advice.advice[1].population == "General population"

    def test_single_object_advice(self) -> None:
        # A single HealthAdvice item (not a list) is normalised to a tuple.
        advice = parse_health_advice(make_health_advice_payload(advice=make_health_advice_entry()))
        assert len(advice.advice) == 1
        assert advice.advice[0].population == "General population"

    def test_missing_root(self) -> None:
        with pytest.raises(
            LondonAirUpdateError, match="Missing or invalid 'AirQualityIndexHealthAdvice'"
        ):
            parse_health_advice({})

    def test_root_not_dict(self) -> None:
        with pytest.raises(
            LondonAirUpdateError, match="Missing or invalid 'AirQualityIndexHealthAdvice'"
        ):
            parse_health_advice({"AirQualityIndexHealthAdvice": []})

    def test_missing_banding(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualityBanding'"):
            parse_health_advice({"AirQualityIndexHealthAdvice": {}})

    def test_banding_not_dict(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="Missing or invalid 'AirQualityBanding'"):
            parse_health_advice({"AirQualityIndexHealthAdvice": {"AirQualityBanding": []}})

    def test_unparseable_lower_index(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="@LowerAirQualityIndex"):
            parse_health_advice(make_health_advice_payload(lower_index="abc"))

    def test_unparseable_upper_index(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="@UpperAirQualityIndex"):
            parse_health_advice(make_health_advice_payload(upper_index="abc"))

    def test_missing_health_advice_key(self) -> None:
        payload = {
            "AirQualityIndexHealthAdvice": {
                "AirQualityBanding": {
                    "@AirQualityBand": "Low",
                    "@LowerAirQualityIndex": "1",
                    "@UpperAirQualityIndex": "3",
                }
            }
        }
        with pytest.raises(LondonAirUpdateError, match="Missing 'HealthAdvice' key"):
            parse_health_advice(payload)

    def test_advice_not_object(self) -> None:
        with pytest.raises(LondonAirUpdateError, match="HealthAdvice entry is not a JSON object"):
            parse_health_advice(make_health_advice_payload(advice=["not-a-dict"]))


class TestOptionalEmptyStr:
    def test_string(self) -> None:
        assert _optional_empty_str({"k": "v"}, "k") == "v"

    def test_missing(self) -> None:
        assert _optional_empty_str({}, "k") is None

    def test_none_value(self) -> None:
        assert _optional_empty_str({"k": None}, "k") is None

    def test_empty_string(self) -> None:
        assert _optional_empty_str({"k": ""}, "k") is None

    def test_non_string(self) -> None:
        assert _optional_empty_str({"k": 42}, "k") == "42"
