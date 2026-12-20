"""Small independent oracles for WISE association, coadds and joint peaks."""

import csv
import itertools
import math
import statistics
import warnings

import numpy as np
import pytest
from astropy.stats.bayesian_blocks import PointMeasures
from astropy.time import Time

import rastropy as rt
from docs.benchmarks.infrared_survey import convert
from examples import infrared_search as ir
from rastropy.stats import bayesian_blocks as accelerated


def obs(t, parent=1, key=0, dist=1.0, mag=12.0, **kw):
    record = dict(
        parent=parent,
        mjd=t,
        dist=dist,
        allwise=key,
        cc=b"00",
        quality=b"--" if key else b"AB",
        frame=int(key == 0),
        qi=float(key == 0),
        w1=mag,
        e1=0.1,
        w2=mag,
        e2=0.01,
    )
    record.update(kw)
    return tuple(record[k] for k in ir.FIELDS.names)


def table(*rows):
    return np.array(list(rows), dtype=ir.FIELDS)


def test_roundtrip_keeps_keys_masks_order_and_missing(tmp_path):
    rows = table(obs(500, 7, key=3127122701351000543, e1=math.nan), obs(555, 1, w2=math.nan))
    ids = np.array([1, 7, 17])
    path = tmp_path / "input.fits"
    convert.build(path, ids, rows)
    actual, data = ir.read(path)
    np.testing.assert_array_equal(ids, actual)
    assert data.tobytes() == rows.tobytes()
    assert len(data) == 2 and math.isnan(data[0]["e1"]) and math.isnan(data[1]["w2"])
    with pytest.raises(OSError):
        convert.build(path, ids, rows)
    assert ir.END_MJD == Time("2023-01-01T00:00:00", scale="utc").mjd


def test_assign_before_quality_and_keep_ties():
    rows = table(
        obs(203, key=700, dist=0.5),
        obs(100, key=600, dist=0.5, e1=math.nan),
        obs(100, key=700, dist=0.5),
        obs(201, key=600, dist=0.5),
        obs(399, dist=0.25, cc=b"D0"),
        obs(399, dist=0.8),
        obs(400, dist=0.5, mag=13.0),
        obs(400, dist=0.5, mag=15.0),
        obs(59945, dist=0.01, key=100),
        obs(100, 2, key=700, dist=0.3),
        obs(202, 2, key=600, dist=0.7),
    )
    date, assoc, first, clean = ir.select(np.array([1, 2]), rows)
    assert np.flatnonzero(~date).tolist() == [8]
    assert np.flatnonzero(~assoc).tolist() == [0, 2, 8, 10]
    assert first.tolist() == [1, 3, 4, 6, 9]
    assert clean.tolist() == [3, 6, 9]


@pytest.mark.parametrize(
    ("change", "ok"),
    [
        (dict(quality=b"AB"), True),
        (dict(quality=b"BA"), True),
        (dict(quality=b"AA"), True),
        (dict(quality=b"BB"), True),
        (dict(quality=b"BC"), False),
        (dict(quality=b"UA"), False),
        (dict(e1=0.2), True),
        (dict(e2=np.nextafter(0.2, 1.0)), False),
        (dict(w1=math.inf), False),
        (dict(e2=math.nan), False),
        (dict(w2=math.nan), False),
        (dict(e2=0), False),
        (dict(e1=-1), False),
        (dict(qi=0.0), False),
        (dict(frame=0), False),
        (dict(cc=b"0B"), False),
        (dict(cc=b"10"), False),
        (dict(key=1234, quality=b"ZZ"), True),
    ],
)
def test_two_band_flags(change, ok):
    rows = table(obs(55555.0, **change))
    *_, indices = ir.select(np.array([1]), rows)
    assert indices.tolist() == ([0] if ok else [])


@pytest.mark.parametrize(
    ("ids", "rows", "message"),
    [
        ([1, 1], [obs(1)], "unique"),
        ([2, 1], [obs(1)], "unique"),
        ([2], [obs(1)], "unknown"),
        ([2], [obs(1, 3)], "unknown"),
        ([1], [obs(1, dist=2.000001)], "metadata"),
        ([1], [obs(math.nan)], "metadata"),
    ],
)
def test_reject_foreign_metadata(ids, rows, message):
    with pytest.raises(ValueError, match=message):
        ir.prepare(np.array(ids), table(*rows))


@pytest.mark.parametrize("empty", [True, False])
def test_no_measurements_or_rejected_measurements(empty):
    rows = table() if empty else table(obs(100.0, e2=0.0), obs(200.0, e1=0.0))
    visits, audit = ir.prepare(np.array([1, 2]), rows)
    assert visits.flux.shape == visits.errors.shape == (2, 0)
    assert (audit.assignment == -1).all()
    assert ir.fit(visits, None) == [None, None]
    assert ir.detect(visits, [None, None])[0] == [ir.Prediction(k, 0, False, None) for k in (1, 2)]


def test_gap_and_minimum_exposures():
    rows = table(
        *(obs(t) for t in [0.0, 60.0, 120.0, 181.0, 241.0, 302.0, 304.0, 303.0]), obs(70, 3)
    )
    v, m = ir.prepare(np.array([1, 2, 3]), rows)
    assert m.assignment.tolist() == [0, 0, 0, -1, -1, 1, 1, 1, -1]
    assert v.offsets.tolist() == [0, 2, 2, 2]
    assert v.counts.tolist() == [3, 3] and v.times.tolist() == [60.0, 303.0]


def independent(values, errors):
    f = [math.pow(10, -0.4 * (v - 12)) for v in values]
    center = statistics.median(f)
    s = math.sqrt(
        math.fsum((x * 0.4 * math.log(10) * e) ** 2 for x, e in zip(f, errors, strict=True))
    )
    spread = 1.4826 * statistics.median(abs(v - center) for v in f)
    return center, max(s / len(f), spread / math.sqrt(len(f)))


@pytest.mark.parametrize("seed", range(8))
def test_medians_and_errors_against_separate_python_groups(seed):
    rng = np.random.default_rng(seed)
    rows, truth = [], []
    ids = np.arange(1, 6)
    for name in ids:
        for g, k in enumerate(rng.integers(1, 60, 9)):
            group = [
                obs(
                    56333 + g * 181 + i / 90,
                    name,
                    mag=rng.normal(11, 0.2),
                    w2=rng.normal(11, 0.005),
                    e1=0.05,
                    e2=rng.uniform(0.05, 0.2),
                )
                for i in range(k)
            ]
            rows.extend(group)
            if k >= 3:
                truth.append(
                    (
                        statistics.median(r[1] for r in group),
                        k,
                        *(
                            independent([r[i] for r in group], [r[i + 1] for r in group])
                            for i in (8, 10)
                        ),
                    )
                )
    rng.shuffle(rows)
    a = table(*rows)
    before = a.tobytes()
    v, m = ir.prepare(ids, a)
    assert a.tobytes() == before
    assert np.bincount(m.assignment[m.assignment >= 0]).tolist() == v.counts.tolist()
    for j, (t, n, w1, w2) in enumerate(truth):
        assert t == v.times[j] and v.counts[j] == n
        np.testing.assert_allclose(
            [v.flux[:, j], v.errors[:, j]], np.array([w1, w2]).T, rtol=1e-11, atol=1e-15
        )
    assert len(truth) == len(v.times)


def test_baseline_includes_exact_threshold_and_recomputes():
    # 3 and 4 give a combined uncertainty of exactly 5 for the first
    # comparison. The new scatter 12.5 admits 75 and rejects its successor.
    t = np.arange(3, dtype=float)
    s = np.array([3.0, 4.0, 1.0])
    edge = np.array([0.0, 0.5, 1.5, 2.0])
    for v, expected in [(75.0, [0, 0, 0]), (np.nextafter(75.0, 100.0), [0, 0, 1])]:
        result = ir.baseline(t, np.array([0.0, 25.0, v]), s, edge)
        assert result.high.tolist() == expected
    result = ir.baseline(t, np.array([0.0, np.nextafter(25.0, 50.0), 26.0]), s, edge)
    assert result.high.tolist() == [False, True, True]


def test_joint_peak_ties_and_nonoverlapping_bands():
    rng = np.random.default_rng(389)
    n = 5
    t = np.arange(n, dtype=float)
    sigma = np.ones((2, n))
    masks = list(itertools.product([False, True], repeat=n))
    for left, right in itertools.product(masks, repeat=2):
        y = rng.integers(1, 4, size=(2, n)).astype(float)
        pair = tuple(ir.Baseline(0.0, 0.0, 0.0, np.array(mask)) for mask in (left, right))
        result = ir.peak(t, y, sigma, pair)
        joint = [i for i in range(n) if left[i] and right[i]]
        runs = []
        for _, group in itertools.groupby(enumerate(joint), key=lambda p: p[1] - p[0]):
            visit = [j for i, j in group]
            if len(visit) < 2:
                continue
            w1, w2 = (max(visit, key=band.__getitem__) for band in y)
            runs.append(ir.Peak(visit[0], visit[-1], w1, w2, y[0, w1] + y[1, w2]))
        assert result == max(runs, key=lambda p: p.score, default=None)


def test_same_fit_and_output_with_a_missing_host_and_a_singleton(tmp_path):
    data = []
    for i in range(12):
        first = 55555.0 + i * 180
        for j in range(5):
            y = 10.0 if 4 <= i <= 6 else 12.0
            data.append(obs(first + 0.125 * j, mag=y, e1=0.01))
    data.extend(obs(55555 + j, 3) for j in range(4))
    v, _ = ir.prepare(np.array([1, 2, 3]), table(*data))
    before = [x.tobytes() for x in v]
    original = PointMeasures.fit
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        stock = ir.fit(v)
        with rt.capture_dispatch() as calls:
            fast = ir.fit(v, accelerated)
            with rt.accelerate_bayesian_blocks():
                scoped = ir.fit(v)
    assert PointMeasures.fit is original and not log
    assert dict(calls) == {("stats.bayesian_blocks", "rust", "measures"): 4}
    assert [a.tobytes() for a in v] == before
    out = []
    for i, edges in enumerate((stock, fast, scoped)):
        assert edges[1:] == [None, None]
        for a, b in zip(stock[0], edges[0], strict=True):
            assert (a.shape, a.dtype, a.strides, a.flags.num, a.tobytes()) == (
                b.shape,
                b.dtype,
                b.strides,
                b.flags.num,
                b.tobytes(),
            )
        choices, _ = ir.detect(v, edges)
        assert choices[0].passes and choices[0].peak.date == 55555.0 + 4 * 180 + 0.25
        assert [p.visits for p in choices] == [12, 0, 1]
        path = tmp_path / f"out{i}.csv"
        ir.save(path, choices)
        out.append(path.read_bytes())
        with pytest.raises(FileExistsError):
            ir.save(path, choices)
    assert out[0] == out[1] == out[2]
    rows = list(csv.DictReader(out[0].decode().splitlines()))
    assert len(rows) == 3 and rows[2]["date"] == rows[1]["date"] == ""
    assert rows[0]["first"] == "56275.25" and rows[0]["last"] == "56635.25"
