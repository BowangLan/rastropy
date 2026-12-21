"""Test a retrospective update from the original peak, with a separate evaluation sample."""

from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_update import sample, study
from docs.benchmarks.keller_sample.worker import bindings
from examples import ztf_update as app


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("span", [0.5, 0.666667, 1.0, 2.315])
@pytest.mark.parametrize("where", ["first", "middle", "last"])
def test_limits_reproduce_seed_and_original_grid(band, span, where):
    original, widths, step = app.grid(band, span)
    seed = dict(first=0, middle=len(original) // 2, last=len(original) - 1)[where]
    j, h, expected = study.checked_grid(band, seed, span)
    p, w, left, df = app.local_grid(band, span, seed)
    np.testing.assert_array_equal(p, expected)
    np.testing.assert_array_equal(w, widths)
    assert h == df == step / 64
    assert j == left and len(p) <= (2561 if band == "short" else 25601)
    assert np.all(np.diff(p) < 0)
    assert p[seed * 64 - j] == original[seed]
    indices = np.arange(j, j + len(p))
    np.testing.assert_array_equal(p[indices % 64 == 0], original[indices[indices % 64 == 0] // 64])
    with pytest.raises(ValueError, match="bounds"):
        app.limits(band, span, len(original))


@pytest.mark.parametrize("span", [np.nan, np.inf, 0, -2.0])
def test_nonpositive_or_nonfinite_span(span):
    with pytest.raises(ValueError, match="span"):
        app.limits("long", span, 10)


@pytest.mark.parametrize("idx", [-1, True, 5.0, 3001])
def test_missing_seed(idx):
    with pytest.raises(ValueError, match="bounds"):
        app.local_grid("short", 1, idx)


@pytest.mark.parametrize(
    "line",
    [
        "",
        "A,long,0\nA,short,1",
        "B,other,4",
        "A,short,-1",
        "A,long",
        "A,short,0,9",
        "A,long,1.5",
        ",long,2",
    ],
)
def test_require_one_integer_peak_per_object(tmp_path, line):
    path = tmp_path / "seeds.csv"
    path.write_text("name,band,index\n" + line + "\n")
    with pytest.raises(ValueError):
        app.read_seeds(path)


def test_preserve_all_original_peaks_exactly(tmp_path, monkeypatch):
    def unused(*args, **kwargs):
        pytest.fail("a planning pass must never run a search")

    assert sample.seeds() == sample.SEEDS.read_bytes()
    old, new, held = sample.observations()
    assert [sum(map(len, x.values())) for x in (old, new, held)] == [20879, 36017, 9656]
    assert set(old) == set(new) == set(held) == set(study.previous.TARGETS)
    with monkeypatch.context() as scope:
        scope.setattr(BoxLeastSquares, "power", unused)
        plans = app.run(*study.INPUT, tmp_path / "plan.csv", plan=True)
    assert sum(row["periods"] for row in plans) == 1_597_506
    assert Counter(row["periods"] for row in plans) == {25601: 62, 2561: 4}
    assert len(plans) == 66
    for i, name in enumerate(old):
        a, b = plans[2 * i : 2 * i + 2]
        assert a["name"] == b["name"] == name
        assert (a["fit"], b["fit"]) == study.FITS
        assert a["epochs"] == len(old[name])
        assert b["epochs"] == len(old[name]) + len(new[name])
        assert a["origin_hjd"] == b["origin_hjd"] == float(old[name][0]["hjd"])
        assert all(a[k] == b[k] for k in ("periods", "band", "seed", "grid_step", "first_index"))
        span = float(old[name][-1]["hjd"]) - a["origin_hjd"]
        p, _, start, _ = app.local_grid(a["band"], span, a["seed"])
        np.testing.assert_array_equal(p, study.checked_grid(a["band"], a["seed"], span)[-1])
        ref = sample.read(i)["science"]["bands"][a["band"]]
        assert p[64 * a["seed"] - start] == ref["candidate"]["days"]


def test_reject_overlaps_but_accept_distinct_chronological_observations():
    a = dict(expid="001", hjd=2)
    b = dict(expid="2", hjd=3)
    sample.disjoint([a], [b])
    with pytest.raises(ValueError, match="reused"):
        sample.disjoint([a], [dict(b, expid="1")])
    for hjd in (1, 2):
        with pytest.raises(ValueError, match="overlapping"):
            sample.disjoint([a], [dict(b, hjd=hjd)])


@pytest.mark.parametrize(
    "mjd,accepted", [(60309.9999, False), (60310, True), (61040.9999, True), (61041, False)]
)
def test_time_window(mjd, accepted):
    row = dict(mjd=mjd, programid=1, filtercode="zr", catflags=32767)
    assert sample.held_out(row) is accepted
    assert not sample.held_out(dict(row, catflags=32768))
    assert not sample.held_out(dict(row, programid=4))
    assert not sample.held_out(dict(row, filtercode="zu"))


def test_same_inputs_and_output_on_the_short_band(tmp_path):
    # Use an observed short-band candidate. Compare to independent public calls
    # without depending on across-platform agreement of transit_time's last bit.
    seeds = app.read_seeds(study.INPUT[2])
    name, (band, seed) = next((n, s) for n, s in seeds.items() if s[0] == "short")
    original = bindings()
    ordinary = tmp_path / "ordinary.csv"
    scoped = tmp_path / "scoped.csv"
    before = app.run(*study.INPUT, ordinary, target=name)
    after = app.run(*study.INPUT, scoped, target=name, rust=True)
    assert bindings() == original
    assert before == after and ordinary.read_bytes() == scoped.read_bytes()
    assert len(before) == 2
    old, extra = (app.read_rows(path, [name])[name] for path in study.INPUT[:2])
    span = float(old[-1]["hjd"]) - float(old[0]["hjd"])
    first, step, p = study.checked_grid(band, seed, span)
    for row, obs in zip(before, (old, old + extra), strict=True):
        t, y, _ = app.series(obs)
        model = BoxLeastSquares(t, y)
        w = app.grid(band, 0.1)[1]
        r = model.power(p, w, method="fast", objective="likelihood", oversample=10)
        k = int(np.argmax(r.power))
        m = model.transit_mask(t, p[k], r.duration[k], r.transit_time[k])
        assert row["frequency_index"] == first + k and row["grid_step"] == step
        assert row["days"] == p[k] and row["duration_days"] == r.duration[k]
        assert row["depth_mag"] == r.depth[k] and row["center_days"] == r.transit_time[k]
        assert row["maxima"] == np.count_nonzero(r.power == r.power[k])
        assert row["in_transit"] == m.sum()
        assert row["exposure_ids"].split() == [obs[j]["expid"] for j in np.flatnonzero(m)]
    with pytest.raises(FileExistsError):
        app.run(*study.INPUT, scoped, target=name)
    assert ordinary.read_bytes() == scoped.read_bytes()


def test_bad_rows_and_missing_targets_do_not_leave_output(tmp_path):
    f = tmp_path / "missing.csv"
    out = tmp_path / "out.csv"
    f.write_text("name,expid,hjd,mag,magerr,filtercode\nA,1,0,20,0.2,zr\n")
    with pytest.raises(ValueError, match="missing observations"):
        app.run(study.INPUT[0], f, study.INPUT[2], out, target=study.PRACTICE, plan=True)
    for row in ("A,1,0", "A,-1,0,20,0.2,zr", "A,1,0,20,0.2,zr,too_many"):
        f.write_text(",".join(app.INPUT) + "\n" + row + "\n")
        with pytest.raises(ValueError, match="complete"):
            app.read_rows(f, ["A"])
    f.write_text("name,expid,expid,hjd,mag,magerr,filtercode\nA,1,2,0,20,0.2,zr\n")
    with pytest.raises(ValueError, match="columns"):
        app.read_rows(f, ["A"])
    with pytest.raises(ValueError, match="missing discovery"):
        app.run(*study.INPUT, out, target="unknown", plan=True)
    with pytest.raises(ValueError, match="planning"):
        app.run(*study.INPUT, out, plan=True, rust=True)
    assert not out.exists()


def test_both_blocks_are_balanced():
    order = study.schedule()
    assert order == study.schedule() and len(order) == 9
    assert order[0] == list(study.ARMS)
    for block in (order[1:5], order[5:]):
        for column in zip(*block, strict=True):
            assert Counter(column) == Counter(study.ARMS)
        assert Counter(p for row in block for p in pairwise(row)) == Counter(
            permutations(study.ARMS, 2)
        )
