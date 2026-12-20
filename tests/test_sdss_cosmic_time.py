"""End-to-end SDSS example, including scans of each independent source field."""

import sys
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits

import rastropy as rt
from examples import sdss_cosmic_time as script


def fields():
    n = 145
    idx = np.arange(n, dtype="i4")
    vi = np.resize([0.1, 0.4, 0.8, 1.0, 3.0, 6.0, 0.0, -1.0, np.nan, np.inf, 6.001, 0.4], n)
    pipe = np.linspace(0.0, 5.93, n, dtype="f4")
    pipe[3:8] = [-0.0, np.inf, np.nan, -1.0, 6.1]
    return dict(
        PLATE=(idx % 3 + 200, "J"),
        MJD=(59000 + idx % 15, "J"),
        FIBERID=(n - idx, "I"),
        Z_VI=(vi, "D"),
        Z_PIPE=(pipe, "E"),
        Z=(vi, "D"),
    )


def catalog(tmp_path, missing="", change=None):
    data = fields()
    cols = [
        fits.Column(name=k, format=fmt, array=a, **((change or {}) if k == "Z_PIPE" else {}))
        for k, (a, fmt) in data.items()
        if k != missing
    ]
    source = tmp_path / "sdss.fits"
    fits.BinTableHDU.from_columns(cols).writeto(source)
    return source


@pytest.mark.parametrize(
    "field,paired", [("Z", False), ("Z_VI", True), ("Z_PIPE", True), ("Z_PIPE", False)]
)
@pytest.mark.parametrize("limit", [None, 40])
def test_original_scoped_and_grouped(tmp_path, field, paired, limit):
    from rastropy import _curved_distances as impl

    src = catalog(tmp_path)
    raw = src.read_bytes()
    info = fields()
    keys = ("Z_PIPE", "Z_VI") if paired else (field,)
    ids = [i for i in range(145) if all(0 < float(info[k][0][i]) <= 6 for k in keys)][:limit]
    z = np.array(info[field][0][ids], dtype="f8")
    obj = script.model()
    expected = [
        obj.lookback_time(z).to_value(u.Gyr),
        obj.comoving_distance(z).to_value(u.Mpc),
        obj.absorption_distance(z),
    ]
    assert len(ids) >= 32
    kwargs = dict(field=field, paired=paired, limit=limit)
    out = tmp_path / "stock.fits"
    grouped = tmp_path / "unique.fits"
    scoped = tmp_path / "scoped.fits"
    assert script.attach(src, out, **kwargs) == len(z)
    assert script.attach(src, grouped, unique=True, **kwargs) == len(z)
    with rt.capture_dispatch() as calls, rt.accelerate_curved_distances():
        assert script.attach(src, scoped, **kwargs) == len(z)
    if impl._SUPPORTED and impl._live():
        assert {k[0] for k in calls if k[1] == "rust"} == set(impl._LABELS)
    assert out.read_bytes() == scoped.read_bytes() == grouped.read_bytes()
    assert src.read_bytes() == raw
    with fits.open(out) as h:
        h.verify("exception")
        tab = h["DISTANCES"]
        assert list(tab.data["ROW"]) == ids
        assert tab.header["PAIRED"] is paired and tab.header["ZFIELD"] == field
        assert tab.header["ROWBASE"] == 0 and tab.header["SOURCE"] == src.name
        assert (tab.header["H0"], tab.header["OM0"], tab.header["ODE0"], tab.header["TCMB0"]) == (
            70.0,
            0.3,
            0.65,
            2.7255,
        )
        for key in script.IDS:
            np.testing.assert_array_equal(tab.data[key], info[key][0][ids])
        assert tab.data["Z"].astype(float).tobytes() == z.tobytes()
        for k, unit, want in zip(
            ("LOOKBACK", "DC", "X"), ("Gyr", "Mpc", None), expected, strict=True
        ):
            assert tab.columns[k].unit == unit
            assert tab.data[k].astype(float).tobytes() == want.tobytes()
    with pytest.raises(OSError):
        script.attach(src, out, **kwargs)
    assert out.read_bytes() == scoped.read_bytes()


@pytest.mark.parametrize(
    "case", ["missing", "wrong", "pair", "limit", "bool", "unit", "null", "empty"]
)
def test_invalid_file_or_options_do_not_write(tmp_path, case):
    source = catalog(
        tmp_path,
        missing="FIBERID" if case == "missing" else "",
        change={"unit": "K"} if case == "unit" else None,
    )
    if case == "empty":
        with fits.open(source, mode="update") as h:
            h[1].data["Z_PIPE"][:] = np.nan
    elif case == "null":
        with fits.open(source, mode="update") as h:
            h[1].columns["FIBERID"].null = -1
    kwargs = {"field": "Z_PIPE"}
    if case == "limit":
        kwargs["limit"] = 0
    if case == "bool":
        kwargs["limit"] = True
    if case == "pair":
        kwargs.update(field="Z", paired=True)
    if case == "wrong":
        kwargs["field"] = "UNKNOWN"
    dest = tmp_path / "result.fits"
    with pytest.raises(ValueError):
        script.attach(source, dest, **kwargs)
    assert not dest.exists()


def test_cli(tmp_path, monkeypatch, capsys):
    source = catalog(tmp_path)
    output = Path(tmp_path, "from-cli.fits")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sdss_cosmic_time",
            str(source),
            "-o",
            str(output),
            "--field",
            "Z_VI",
            "--paired",
            "--unique",
            "--limit",
            "48",
        ],
    )
    script.main()
    assert (
        capsys.readouterr().out == "Saved 48 spectra with distances and lookback times using Z_VI\n"
    )
    assert len(fits.getdata(output)) == 48
