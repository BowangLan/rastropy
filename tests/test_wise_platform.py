"""Track the boundary between photometry, coaddition and Bayesian Blocks."""

import base64

import numpy as np
import pytest

from docs.benchmarks.wise_platform import study
from examples import infrared_search as app


def sample():
    p = np.array([4, 7, 9])
    r = np.zeros(11, dtype=app.FIELDS)
    r["parent"] = [4] * 6 + [7] * 5
    r["mjd"] = [2, 0, 62, 165, 164, 230, 1, 2, 3, 4, 5]
    r["quality"], r["frame"], r["qi"], r["cc"] = b"AA", 1, 1, b"00"
    r["w1"] = [12, 13, 11, 12, 13, 13, 14, 11, 11.5, 12.1, 13]
    r["w2"], r["e1"], r["e2"] = 12, 0.01, 0.12
    r["cc"][8] = b"AA"
    v, m = app.prepare(p, r)
    x = study.photometry.magnitudes(r, m.clean)
    f = np.stack([10.0 ** (-0.4 * (band - 12.0)) for band in x])
    return v, m, r, x, f


@pytest.mark.parametrize("position_dependent", [False, True])
def test_exact_flux_lookup_even_when_one_repeated_magnitude_differs(position_dependent):
    v, m, _, x, f = sample()
    if position_dependent:
        f[1, -1] = np.nextafter(f[1, 0], 2.0)
    table = study.pack(x, f, m, v)
    assert table["unique"] is (not position_dependent)
    assert len(base64.b64decode(table["flux"])) == 8 * (
        f.size if position_dependent else np.unique(x).size
    )
    assert study.unpack(x, table).tobytes() == f.tobytes()
    with pytest.raises(ValueError, match="order"):
        study.unpack(x[:, ::-1], table)
    with pytest.raises(ValueError, match="magnitude set"):
        study.unpack(x, dict(table, keys="0" * 64))
    with pytest.raises(ValueError, match="conversion bytes|exposure fluxes"):
        study.unpack(x, dict(table, expanded="0" * 64))
    with pytest.raises(ValueError):
        study.unpack(x, dict(table, flux="!" + table["flux"]))


def test_original_table_format_and_even_odd_visits():
    v, m, r, x, f = sample()
    old = study.pack(x, f, m, v)
    del old["order"], old["unique"]
    prepared = study.prepare(v, m, r, study.unpack(x, old))
    assert study.check.arrays(*v) == study.check.arrays(*prepared)
    assert prepared.counts.tolist() == [3, 4] and list(prepared.offsets) == [0, 1, 2, 2]
    assert prepared.flux[0, 0] == 1
    assert prepared.flux[1, 1] == 1
    assert prepared.errors[1, 1] == pytest.approx(0.12 * 0.4 * np.log(10) / 2)
    assert list(m.assignment) == [0, 0, 0, -1, -1, -1, 1, 1, -1, 1, 1]
    # A factor of two in W1 propagates to both formal errors and scatter.
    f[0] *= 2
    changed = study.prepare(v, m, r, f)
    for a, b in ((changed.errors, v.errors), (changed.flux, v.flux)):
        np.testing.assert_array_equal(a[0], 2 * b[0])
        np.testing.assert_array_equal(a[1], b[1])
    with pytest.raises(ValueError, match="visit sizes"):
        study.prepare(v._replace(counts=v.counts + 1), m, r, f)


@pytest.mark.parametrize("wrong", [0.0, -1.0, np.nan, np.inf])
def test_refuse_corrupted_or_missing_flux(wrong):
    v, m, r, x, f = sample()
    with pytest.raises(ValueError, match="paired"):
        study.pack(x, f.astype("f4"), m, v)
    with pytest.raises(ValueError, match="positive"):
        study.prepare(v, m, r, f[:, :-1])
    f[0, 2] = wrong
    with pytest.raises(ValueError, match="finite"):
        study.pack(x, f, m, v)
    with pytest.raises(ValueError, match="positive"):
        study.prepare(v, m, r, f)


def test_no_good_rows():
    v, _, r, _, _ = sample()
    r["cc"] = b"11"
    empty, m = app.prepare(v.parents, r)
    assert study.prepare(empty, m, r, np.empty((2, 0))) is empty
    with pytest.raises(ValueError, match="empty visit sizes"):
        study.prepare(v, m, r, np.empty((2, 0)))
