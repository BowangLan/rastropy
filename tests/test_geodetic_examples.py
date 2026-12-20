"""Exercise the observatory and Fermi examples, including public file semantics."""

import json
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import EarthLocation
from astropy.io import fits
from astropy.table import Table

import rastropy as rt
from examples.fermi_earth import FIELDS, read_tracks, track
from examples.observatory_sites import positions
from rastropy.coordinates import _geodetic as impl

SUPPORTED = impl._SUPPORTED and rt._native.short_stack_fp_supported()
NATIVE = (impl._NAME, "rust", "ellipsoid")
REFERENCE = (impl._NAME, "astropy", "outside fast domain")


def file(path, *, start=1, key=None, unit=None, mission="LAT", ref=51910.0, rows=5):
    cols = []
    for i, (name, label) in enumerate(FIELDS.items()):
        data = start + i + np.arange(rows, dtype=float)
        if name == "LON_GEO":
            data = np.linspace(-180, 180, rows)
        if name == "LAT_GEO":
            data = np.linspace(-25, 25, rows)
        if name == "RAD_GEO":
            data += 520000
        if name == key:
            if unit:
                label = unit
            else:
                data[-1] = np.nan
        fmt = "D" if label != "deg" else "E"
        cols.append(fits.Column(name=name, array=data, format=fmt, unit=label))
    hdu = fits.BinTableHDU.from_columns(cols, name="SC_DATA")
    for k, v in dict(
        TELESCOP="GLAST",
        INSTRUME=mission,
        TIMESYS="TT",
        TIMEUNIT="s",
        MJDREFI=ref,
        MJDREFF=0.00074287037037037,
        TIMEREF="LOCAL",
        TIMEZERO=0.0,
        TASSIGN="SATELLITE",
    ).items():
        hdu.header[k] = v
    hdu.writeto(path, checksum=True)
    return path


def compare(tmp_path, fun, inputs, expected, fmt):
    results = []
    for enabled in (False, True):
        dest = tmp_path / f"out{enabled}"
        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_geodetic() if enabled else nullcontext(),
        ):
            out = fun(inputs, dest)
        assert calls == ({NATIVE: expected} if enabled and SUPPORTED else {})
        results.append((dest.read_bytes(), out))
        with pytest.raises(OSError, match="already exists"):
            fun(inputs, dest)
        assert dest.read_bytes() == results[-1][0]
        saved = Table.read(dest, format=fmt)
        assert out.colnames == saved.colnames
        for name in saved.colnames:
            assert out[name].unit == saved[name].unit
            np.testing.assert_array_equal(out[name], saved[name])
    assert results[0][0] == results[1][0]
    return results[0][1]


def test_file_to_file_and_preserved_intervals(tmp_path):
    a = file(tmp_path / "first")
    b = file(tmp_path / "second", start=30)
    originals = [p.read_bytes() for p in (a, b)]
    out = compare(tmp_path, track, (a, b), 1, "fits")
    assert len(out) == 10 and out.colnames == ["START", "STOP", "X", "Y", "Z"]
    assert out["START"].tolist() == [1, 2, 3, 4, 5, 30, 31, 32, 33, 34]
    assert out.meta["TIMESYS"] == "TT" and out.meta["DATUM"] == "WGS84"
    assert out.meta["FRAME"] == "ECEF" and out.meta["SAMPLE"] == "START"
    ref = EarthLocation.from_geodetic(-180.0, -25.0, 520005.0)
    assert [out[k][0] for k in "XYZ"] == [q.to_value(u.m) for q in ref.to_geocentric()]
    assert originals == [p.read_bytes() for p in (a, b)]


@pytest.mark.parametrize("k", FIELDS)
@pytest.mark.parametrize("unit", [None, "rad"])
def test_bad_units_and_invalid_fields_raise_before_publication(tmp_path, k, unit):
    f = file(tmp_path / "input", key=k, unit=unit)
    dest = tmp_path / "out"
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_geodetic(),
        pytest.raises(ValueError, match=k),
    ):
        track([f], dest)
    assert not calls and not dest.exists()


def test_empty_mismatched_and_overlapping_inputs(tmp_path):
    a = file(tmp_path / "first")
    b = file(tmp_path / "second", start=3)
    for paths, msg in (
        ((), "at least one"),
        ((a, b), "disjoint"),
        ((b, a), "disjoint"),
        ((a, file(tmp_path / "other", ref=51920)), "inconsistent"),
        ((file(tmp_path / "zero", rows=0),), "empty"),
        ((file(tmp_path / "instrument", mission="OTHER"),), "Fermi"),
    ):
        with pytest.raises(ValueError, match=msg):
            read_tracks(paths)


def test_site_names_aliases_units_and_utf8(tmp_path):
    record = dict(
        name="Cerro Sur",
        longitude_unit="degree",
        latitude_unit="degree",
        elevation_unit="meter",
        longitude=-76.3,
        latitude=-42.1,
        elevation=2343.0,
        aliases=["c-sur"],
        timezone="UTC",
    )
    source = tmp_path / "sites.json"
    source.write_text(
        json.dumps({"south": record, "north": dict(record, name="Étoile", latitude=50)})
    )
    original = source.read_bytes()
    out = compare(tmp_path, positions, source, 2, "ascii.ecsv")
    assert out["name"].tolist() == ["Cerro Sur", "Étoile"]
    assert out["code"].tolist() == ["south", "north"]
    assert out["z"][0] < 0 < out["z"][1]
    assert source.read_bytes() == original
    record2 = dict(record, name="Other", aliases=["south"])
    source.write_text(json.dumps({"south": record, "north": record2}))
    with pytest.raises(ValueError, match="alias"):
        positions(source, tmp_path / "ambiguous")
    assert not (tmp_path / "ambiguous").exists()


def test_fermi_chart_examples(tmp_path, monkeypatch):
    """Run the three copyable examples and check the owners they leave behind."""
    import re
    from pathlib import Path

    from rastropy import _fits_detach

    chart = Path(__file__).resolve().parents[1] / "docs/benchmarks/development364/compare.html"
    code = dict(re.findall(r"(job|close|call):`([^`]+)`", chart.read_text()))
    assert set(code) == {"job", "call", "close"}
    monkeypatch.chdir(tmp_path)
    small = file(tmp_path / "start.fits", rows=16384)
    path = tmp_path / "input.fits"
    with fits.open(small, memmap=False) as hdus:
        cols = hdus[1].columns + fits.ColDefs(
            [fits.Column(name=f"VECTOR{i}", format="3E") for i in range(3)]
        )
        fits.BinTableHDU.from_columns(cols, header=hdus[1].header).writeto(path)
    original = path.read_bytes()
    _, (_, _, lon, lat, height) = read_tracks([path])
    for key, example in code.items():
        context = dict(paths=[path], path=path, lon=lon, lat=lat, height=height)
        with rt.capture_dispatch() as calls:
            exec(compile(example, f"{chart.name}/{key}", "exec"), context)
        expected = {}
        if key != "close" and SUPPORTED:
            expected[NATIVE] = 1
        if key != "call" and _fits_detach._SUPPORTED:
            expected[("fits.HDUList.close", "rust", "column copies")] = 1
        assert calls == expected
        a, b = context["original"], context["fast"]
        if key == "job":
            assert a.colnames == b.colnames and a.meta == b.meta
            assert Path("stock.fits").read_bytes() == Path("both.fits").read_bytes()
        elif key == "close":
            assert len(a) == len(b) == 8
            for x, y in zip(a, b, strict=True):
                assert x.array.flags.owndata and y.array.flags.owndata
                assert x.array.tobytes() == y.array.tobytes()
        else:
            assert a.unit == b.unit and a.value.tobytes() == b.value.tobytes()
        assert path.read_bytes() == original
