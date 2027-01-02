"""Tests for package exports, version, and the py.typed marker."""

from __future__ import annotations

from pathlib import Path

import aiohttp

import pylondonair


class TestExports:
    def test_all_exports_importable(self) -> None:
        for name in pylondonair.__all__:
            assert hasattr(pylondonair, name), f"Missing export: {name}"

    def test_expected_exports(self) -> None:
        expected = {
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
        }
        assert expected.issubset(set(pylondonair.__all__))

    def test_version_is_string(self) -> None:
        assert isinstance(pylondonair.__version__, str)
        assert len(pylondonair.__version__) > 0


class TestNoImportSideEffects:
    def test_no_module_level_session(self) -> None:
        import pylondonair.client as client_module

        for attr in vars(client_module).values():
            assert not isinstance(attr, aiohttp.ClientSession)


class TestPyTyped:
    def test_py_typed_present(self) -> None:
        package_dir = Path(pylondonair.__file__).parent
        assert (package_dir / "py.typed").exists()
