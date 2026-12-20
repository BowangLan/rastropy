"""The public FITS example preserves Gaia IDs and the original epoch conventions."""

import warnings
from contextlib import nullcontext

import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.time import Time

import rastropy as rt
from examples import gaia_motion as app
from rastropy.coordinates import _space_motion as impl


def source(path, n, mode=None):
    rng = np.random.default_rng(39)
    data = [
        rng.permutation(n) + 2**56,
        rng.uniform(0, 360, n),
        rng.uniform(-60, 60, n),
        rng.normal(4, 22, n),
        rng.normal(0, 12, n),
    ]
    if mode == "nan":
        data[3][-1] = np.nan
    if mode == "latitude":
        data[2][-1] = 100.0
    if mode == "zero":
        data[3].fill(0)
        data[4].fill(0)
    columns = []
    for (key, (fmt, unit)), arr in zip(app.COLUMNS.items(), data, strict=True):
        if mode == "missing" and key == "PMRA":
            continue
        if mode == "unit" and key == "PMDEC":
            unit = "rad"
        if mode == "precision" and key == "RA":
            fmt = "E"
        columns.append(fits.Column(name=key, format=fmt, unit=unit, array=arr))
    hdu = fits.BinTableHDU.from_columns(columns, name="GAIA")
    hdu.header.update(
        RADESYS="FK5" if mode == "frame" else "ICRS",
        TIMESYS="TT" if mode == "scale" else "TCB",
        REFEPOCH="unknown" if mode == "epoch" else 2016.0,
    )
    hdu.writeto(path)
    return data


@pytest.mark.parametrize("mode", ["zero", None])
@pytest.mark.parametrize("size", [4, 1024, 2052, 3072])
def test_positions(mode, size, tmp_path, monkeypatch):
    monkeypatch.setattr(app, "BLOCK", 1024)
    path = tmp_path / "input.fits"
    ids, a, b, p, q = source(path, size, mode)
    raw = path.read_bytes()
    t = Time(2025.0, format="jyear", scale="tcb")
    c = SkyCoord(
        ra=a * u.deg,
        dec=b * u.deg,
        pm_ra_cosdec=p * u.mas / u.yr,
        pm_dec=q * u.mas / u.yr,
        frame="icrs",
        obstime=Time(2016.0, format="jyear", scale="tcb"),
    )
    with pytest.warns(erfa.ErfaWarning):
        expected = c.apply_space_motion(new_obstime=t)
    outputs = []
    for name, scope in (("stock", nullcontext), ("current", rt.accelerate_space_motion)):
        dest = tmp_path / (name + ".fits")
        with warnings.catch_warnings(record=True) as notes, rt.capture_dispatch() as calls, scope():
            warnings.simplefilter("always")
            assert app.advance(path, dest) == size
        assert path.read_bytes() == raw
        outputs.append((dest.read_bytes(), [(w.category, str(w.message)) for w in notes]))
        assert len(notes) == len(list(app.chunks(size)))
        with fits.open(dest) as hdus:
            hdu = hdus["POSITIONS"]
            assert hdu.columns.names == ["SOURCE_ID", "RA", "DEC"]
            assert hdu.columns.units == ["", "deg", "deg"]
            assert hdu.header["REFEPOCH"] == 2025.0 and hdu.header["TIMESYS"] == "TCB"
            assert hdu.header["RADESYS"] == "ICRS"
            for key, col in zip(
                hdu.columns.names, (ids, expected.ra.value, expected.dec.value), strict=True
            ):
                assert hdu.data[key].astype(col.dtype).tobytes() == col.tobytes()
    assert outputs[0] == outputs[1]
    native = sum(n for (_, backend, _), n in calls.items() if backend == "rust")
    active = impl._SUPPORTED and rt._native.short_stack_fp_supported()
    assert native == (size // 1024 * 4 if active else 0)


@pytest.mark.parametrize(
    "mode,match",
    [
        ("empty", "empty input"),
        ("epoch", "Julian year"),
        ("scale", "ICRS"),
        ("frame", "ICRS"),
        ("unit", "PMDEC"),
        ("precision", "RA"),
        ("missing", "missing PMRA"),
        ("nan", "expected finite"),
        ("latitude", "Latitude angle"),
    ],
)
def test_invalid_input_no_output(tmp_path, mode, match):
    path = tmp_path / "input.fits"
    source(path, 0 if mode == "empty" else 2048, mode)
    original = path.read_bytes()
    failures = []
    for scope in (nullcontext, rt.accelerate_space_motion):
        dest = tmp_path / "out.fits"
        with scope(), pytest.raises(ValueError, match=match) as caught:
            app.advance(path, dest)
        assert not dest.exists() and path.read_bytes() == original
        failures.append((type(caught.value), str(caught.value)))
    assert failures[0] == failures[1]


def test_previous_file_is_kept_and_uncorrected_method_returns_inputs(tmp_path):
    path, dest = tmp_path / "src.fits", tmp_path / "out.fits"
    _, a, b, _, _ = source(path, 123, "zero")

    def unchanged(ra, dec, *_):
        return ra, dec, False

    app.advance(path, dest, correct=unchanged)
    with fits.open(dest) as hdus:
        data = hdus["POSITIONS"].data
        np.testing.assert_array_equal(data["RA"], a)
        np.testing.assert_array_equal(data["DEC"], b)
    raw = dest.read_bytes()
    with pytest.raises(OSError, match="already exists"):
        app.advance(path, dest, year=2030.0, correct=unchanged)
    assert dest.read_bytes() == raw
