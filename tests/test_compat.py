"""Stateful, import and failure parity for the forwarded workflow surface."""

import importlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import astropy
import numpy as np
import pytest

import rastropy
from rastropy import capture_dispatch, use_backend
from rastropy._config import acceleration_enabled, record_dispatch


@pytest.mark.parametrize(
    "name",
    [
        "units",
        "constants",
        "io",
        "io.fits",
        "io.ascii",
        "modeling",
        "modeling.models",
        "modeling.fitting",
        "nddata",
        "nddata.blocks",
        "nddata.utils",
        "timeseries",
        "timeseries.downsample",
        "visualization",
        "utils",
        "utils.exceptions",
        "units.quantity",
        "coordinates.sky_coordinate",
        "coordinates.matching",
        "table.table",
        "table.operations",
        "table.groups",
        "time.core",
        "time.formats",
        "wcs._wcs",
        "io.fits.hdu.image",
    ],
)
def test_forwarded_modules_preserve_identity(name):
    reference = importlib.import_module(f"astropy.{name}")
    before = (reference.__name__, reference.__package__, reference.__spec__, reference.__loader__)
    actual = importlib.import_module(f"rastropy.{name}")
    local_exports = {
        "coordinates.sky_coordinate": {"SkyCoord"},
        "coordinates.matching": {
            "match_coordinates_sky",
            "search_around_sky",
            "search_around_3d",
        },
        "nddata.blocks": {"block_reduce", "block_replicate"},
        "nddata.utils": {"overlap_slices"},
        "table.table": {"Table", "QTable"},
        "table.operations": {"hstack", "join", "unique", "vstack"},
        "time.core": {"Time"},
        "timeseries.downsample": {"aggregate_downsample"},
    }
    if name == "nddata":
        assert (
            actual is not reference and actual.__name__ == actual.__spec__.name == "rastropy.nddata"
        )
        assert (
            Path(actual.__file__).resolve()
            == Path(rastropy.__file__).resolve().parent / "nddata" / "__init__.py"
        )
        for attr in dir(reference):
            if not attr.startswith("_") and attr not in {
                "blocks",
                "block_reduce",
                "block_replicate",
                "utils",
                "overlap_slices",
            }:
                assert getattr(actual, attr) is getattr(reference, attr)
        for attr in ("block_reduce", "block_replicate"):
            assert getattr(actual, attr) is getattr(actual.blocks, attr)
            assert getattr(actual, attr) is not getattr(reference, attr)
        assert actual.blocks is importlib.import_module("rastropy.nddata.blocks")
        assert actual.utils is importlib.import_module("rastropy.nddata.utils")
        assert actual.overlap_slices is actual.utils.overlap_slices
        assert actual.overlap_slices.__wrapped__ is reference.overlap_slices
    elif name == "timeseries":
        # This package has an explicit local facade, like its downsample shim.
        # Original scientific classes and the reference module remain shared.
        assert actual is not reference
        assert actual.__name__ == actual.__spec__.name == "rastropy.timeseries"
        assert Path(actual.__file__).resolve() == (
            Path(rastropy.__file__).resolve().parent / "timeseries" / "__init__.py"
        )
        for attribute in vars(reference):
            if attribute.startswith("_") or attribute == "downsample":
                continue
            if attribute == "aggregate_downsample":
                assert actual.aggregate_downsample.__wrapped__ is reference.aggregate_downsample
            else:
                assert getattr(actual, attribute) is getattr(reference, attribute), attribute
        shim = importlib.import_module("rastropy.timeseries.downsample")
        assert actual.downsample is shim
        assert shim.aggregate_downsample is actual.aggregate_downsample
    elif name in local_exports:
        parent = importlib.import_module("rastropy." + name.rsplit(".", 1)[0])
        assert actual is not reference
        assert actual.__name__ == actual.__spec__.name == f"rastropy.{name}"
        if name == "coordinates.matching":
            for attribute in local_exports[name]:
                local = getattr(actual, attribute)
                assert local is not getattr(reference, attribute)
                assert local.__wrapped__ is getattr(reference, attribute)
        assert Path(actual.__file__).resolve() == (
            Path(rastropy.__file__).resolve().parent / (name.replace(".", "/") + ".py")
        )
        for attribute in vars(reference):
            if attribute.startswith("__"):
                continue
            expected = parent if attribute in local_exports[name] else reference
            assert getattr(actual, attribute) is getattr(expected, attribute), attribute
    else:
        assert actual is reference
        assert actual.__name__ == reference.__name__
        assert actual.__spec__.name == f"astropy.{name}"
    assert (
        reference.__name__,
        reference.__package__,
        reference.__spec__,
        reference.__loader__,
    ) == before


def test_star_exports_and_missing_imports():
    assert rastropy.units.Unit is astropy.units.Unit
    assert rastropy.__astropy_version__ == astropy.__version__
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("rastropy.not_a_real_module")
    with pytest.raises(AttributeError):
        getattr(rastropy, "not_a_real_module")


def test_unit_registry_and_failure_identity():
    import astropy.units as au
    import rastropy.units as u

    custom = au.def_unit("rastropy_test_furlong", 201.168 * au.m)
    with au.add_enabled_units([custom]):
        assert u.Unit("rastropy_test_furlong") is custom
    with pytest.raises(au.UnitConversionError):
        (1 * u.m).to(u.s)
    assert np.shares_memory(np.arange(5.0) * u.m, np.arange(5.0)) is False


def test_fits_roundtrip_state_and_memmap(tmp_path):
    from astropy.io import fits as ref
    from rastropy.io import fits

    path = tmp_path / "image.fits"
    image = np.arange(120, dtype=np.int16).reshape(10, 12)
    hdu = fits.PrimaryHDU(image)
    hdu.header["BUNIT"] = "adu"
    hdu.writeto(path, checksum=True)
    with ref.open(path, checksum=True, mode="update") as hdus:
        assert hdus[0].header["BUNIT"] == "adu"
        hdus[0].data[3, 4] = 713
    with fits.open(path, memmap=True) as actual, ref.open(path, memmap=True) as expected:
        np.testing.assert_array_equal(actual[0].data, expected[0].data)
        assert actual[0].data[3, 4] == 713
        assert actual[0].header == expected[0].header
    with pytest.raises(OSError):
        hdu.writeto(path)


def test_catalog_coords_time_and_table(tmp_path):
    from rastropy import units as u
    from rastropy.coordinates import SkyCoord
    from rastropy.table import QTable
    from rastropy.time import Time

    sky = SkyCoord([359.999, 0.001, 90] * u.deg, [0, 0, 45] * u.deg)
    assert sky[0].separation(sky[1]).to_value(u.arcsec) == pytest.approx(7.2)
    table = QTable({"sky": sky, "flux": [1, 2, 3] * u.Jy})
    table["flux"][1] = 4 * u.Jy
    table["mjd"] = Time(["2000-01-01", "2001-01-01", "2002-01-01"]).mjd
    path = tmp_path / "catalog.ecsv"
    table.write(path)
    actual = QTable.read(path)
    np.testing.assert_array_equal(actual["flux"], table["flux"])
    np.testing.assert_allclose(actual["sky"].ra.deg, sky.ra.deg)
    t = Time("2016-12-31T23:59:60", scale="utc")
    assert t.isot == "2016-12-31T23:59:60.000"
    assert abs((t.tai.utc - t).to_value(u.s)) < 2e-11


def test_wcs_roundtrip():
    from rastropy.wcs import WCS

    w = WCS(naxis=2)
    w.wcs.crpix = [100.0, 100.0]
    w.wcs.cdelt = [-0.01, 0.01]
    w.wcs.crval = [180, 45]
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    pixels = np.array([[100.0, 100], [50, 150], [123.4, 98.7]])
    np.testing.assert_allclose(w.all_world2pix(w.all_pix2world(pixels, 0), 0), pixels, atol=1e-9)


def test_backend_scoping_env_and_exception_restore(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    assert acceleration_enabled()
    with pytest.raises(RuntimeError), use_backend("astropy"):
        assert not acceleration_enabled()
        with use_backend("auto"):
            assert acceleration_enabled()
        raise RuntimeError
    assert acceleration_enabled()
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    assert not acceleration_enabled()
    with pytest.raises(ValueError):
        with use_backend("rust"):
            pass


def test_dispatch_scoped_and_thread_isolation():
    with capture_dispatch() as outer:
        record_dispatch("x", "rust")
        with capture_dispatch() as inner:
            record_dispatch("y", "astropy", "domain")
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(record_dispatch, "not_captured", "rust").result()
        record_dispatch("x", "rust")
    assert outer == {("x", "rust", ""): 2}
    assert inner == {("y", "astropy", "domain"): 1}
