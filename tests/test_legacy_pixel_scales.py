"""Check the unmodified BASS file job, including selection, geometry and failures."""

from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Table

import rastropy as rt
from examples.legacy_pixel_scales import SIZES, analyze
from rastropy import _native
from rastropy.wcs import _axes


def detector_file(tmp_path, available, suffix=".fits"):
    # The first and last rejected rows have a singular transformation. They
    # must never reach the WCS code. Include reflected and sheared detectors.
    path = tmp_path / ("detectors" + suffix)
    n = available + 3
    i = np.arange(n)
    cuts = np.zeros(n, dtype=np.int32)
    cuts[[0, 3, -1]] = [2, 4, 128]
    table = Table(
        {
            "expnum": 10**10 + i // 4,
            "ccdname": np.array([f"C{j % 4}" for j in i], dtype="S4"),
            "filter": np.where(i % 3, b"g", b"r"),
            "ccd_cuts": cuts,
            "crpix1": i + 0.5,
            "crpix2": i + 1.5,
            "crval1": i % 360 + 0.125,
            "crval2": i % 120 - 60.5,
            "cd1_1": np.where(i % 2, -3.0, 3.0) / 3600,
            "cd1_2": np.ones(n) / 3600,
            "cd2_1": np.full(n, 4.0) / 3600,
            "cd2_2": np.full(n, -2.0) / 3600,
        }
    )
    for key in ("cd1_1", "cd1_2", "cd2_1", "cd2_2"):
        table[key][cuts != 0] = 0.0
    table.write(path, format="fits")
    return path, table


@pytest.mark.parametrize("suffix", [".fits", ".fits.gz"])
def test_bass_file_matches_reference_and_geometry(tmp_path, suffix):
    n = SIZES["medium"]
    path, data = detector_file(tmp_path, n + 1, suffix)
    before = path.read_bytes()
    original, accelerated = tmp_path / "stock.fits", tmp_path / "scoped.fits"
    analyze(path, original, "medium")
    with rt.capture_dispatch() as calls, rt.accelerate_wcs_axes():
        result = analyze(path, accelerated, "medium")
    assert path.read_bytes() == before
    assert original.read_bytes() == accelerated.read_bytes()
    assert len(result) == n
    assert calls[("wcs.WCS.celestial", "rust", "axis metadata")] == n * int(_axes._SUPPORTED)
    numeric = _axes._NUMERIC and _native.short_stack_fp_supported()
    assert calls[("wcs.proj_plane_pixel_scales", "rust", "column norms")] == n * int(numeric)
    kept = np.flatnonzero(data["ccd_cuts"] == 0)[:n]
    for table in (result, Table.read(accelerated)):
        assert table.colnames == ["expnum", "ccdname", "filter", "scale_x", "scale_y", "area"]
        for key in table.colnames[:3]:
            np.testing.assert_array_equal(table[key], data[key][kept])
        assert table["scale_x"].unit == table["scale_y"].unit == u.arcsec
        assert table["area"].unit == u.arcsec**2
        np.testing.assert_allclose(table["scale_x"], 5.0, rtol=1e-14)
        np.testing.assert_allclose(table["scale_y"], np.sqrt(5), rtol=1e-14)
        np.testing.assert_allclose(table["area"], np.where(kept % 2, 2, 10), rtol=1e-14)


@pytest.mark.parametrize("failure", ["insufficient", "missing", "overwrite"])
def test_bass_errors_leave_files_untouched(tmp_path, failure):
    n = SIZES["medium"]
    path, data = detector_file(tmp_path, n - int(failure == "insufficient"))
    target = tmp_path / "target.fits"
    if failure == "overwrite":
        target.write_bytes(b"previous file")
    if failure == "missing":
        del data["cd2_2"]
        data.write(path, overwrite=True)
    before = path.read_bytes()
    kind = {"insufficient": ValueError, "missing": KeyError, "overwrite": OSError}[failure]
    errors = []
    for scope in (nullcontext(), rt.accelerate_wcs_axes()):
        with scope, pytest.raises(kind) as error:
            analyze(path, target, "medium")
        errors.append((type(error.value), str(error.value)))
        assert before == path.read_bytes()
        if failure == "overwrite":
            assert target.read_bytes() == b"previous file"
        else:
            assert not target.exists()
    assert errors[0] == errors[1]
    if failure == "insufficient":
        assert errors[0][1] == "expected 1024 usable detector records"
