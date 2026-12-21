"""Compare streamed SNR periodograms directly to one stock call on the full grid."""

import base64
import csv
import hashlib
import json
import lzma
import platform
import sys
import zlib
from collections import Counter

import numpy as np
import pytest

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.double_wd import audit, worker
from docs.benchmarks.double_wd import protocol as s
from docs.benchmarks.double_wd import run as journal
from docs.benchmarks.eclipse_grid.study import ARMS, SCIENCE, digest
from examples import double_wd_search as app


@pytest.fixture(scope="module")
def curves():
    with lzma.open(app.SAMPLE, "rt", newline="") as f:
        return list(csv.DictReader(f))


def test_counts_on_both_date_selections(curves):
    assert s.sha(app.SAMPLE) == s.SAMPLE
    for year, expected in (
        (2019, (5092, 12670358, 76022126, 8446906)),
        (2023, (13415, 43263489, 259580906, 28842325)),
    ):
        totals = np.zeros(4, dtype=int)
        for star in s.STARS:
            rows = [r for r in curves if r["name"] == star and float(r["mjd"]) < app.CUTOFF[year]]
            first, t, x = app.photometry(rows)
            assert t[0] == 0 and first == float(rows[0]["bjd_tdb_minus_2450000"])
            filters = np.array([r["filtercode"] for r in rows])
            ref = np.median([float(r["mag"]) for r in rows if r["filtercode"] == "zr"])
            for code in set(filters):
                assert np.median(-x[filters == code]) == pytest.approx(ref, abs=1e-13)
            totals += [len(t), *(app.grid(k, float(t[-1]))[0] for k in app.RANGES)]
        assert tuple(totals) == expected


def test_date_cut_precedes_filter_alignment(curves, tmp_path):
    star = s.STARS[0]
    rows = [dict(r) for r in curves if r["name"] == star]
    first, t, x = app.observations(star, 2019)
    for row in rows:
        if float(row["mjd"]) >= app.CUTOFF[2019]:
            row["mag"] = "nan"
    rows[len(t)]["mjd"] = str(app.CUTOFF[2019])
    path = tmp_path / "curve.xz"
    with lzma.open(path, "wt", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    other, u, y = app.observations(star, 2019, path)
    assert first == other
    np.testing.assert_array_equal(t, u)
    np.testing.assert_array_equal(x, y)
    with pytest.raises(ValueError, match="ordered"):
        app.observations(star, 2023, path)


@pytest.mark.parametrize(
    "corruption", ["duplicate", "time", "invalid", "reference", "missing", "small"]
)
def test_photometry_boundaries(curves, corruption):
    rows = [dict(r) for r in curves[:100]]
    if corruption == "duplicate":
        rows[0]["expid"] = rows[1]["expid"]
    if corruption == "time":
        rows[0]["bjd_tdb_minus_2450000"] = rows[1]["bjd_tdb_minus_2450000"]
    if corruption == "invalid":
        rows[0]["filtercode"] = "g"
    if corruption == "reference":
        for r in rows:
            r["filtercode"] = "zi"
    if corruption == "missing":
        rows = []
    if corruption == "small":
        rows = rows[:31]
    with pytest.raises(ValueError, match="ordered"):
        app.photometry(rows)


@pytest.mark.parametrize("limit", [16, 31, 100_000])
def test_partition_and_small_tail(limit):
    for count in (*range(1, 20), *(j * limit + i for j in range(1, 5) for i in range(-8, 9))):
        pairs = list(app.batches(count, limit))
        assert pairs[0][0] == 0 and pairs[-1][1] == count
        assert all(min(8, count) <= b - a <= limit for a, b in pairs)
        assert [b for _, b in pairs[:-1]] == [a for a, _ in pairs[1:]]
    for n, size in ((0, 16), (76, 15)):
        with pytest.raises(ValueError, match="limit"):
            list(app.batches(n, size))


@pytest.mark.parametrize("span", [0.015, 0.35, 1.72, 5.72])
@pytest.mark.parametrize("key", app.RANGES)
def test_original_frequency_steps_and_endpoint_clipping(span, key):
    n, df, w = app.grid(key, span)
    batches = [app.periods(key, df, np.arange(a, b)) for a, b in app.batches(n, 115)]
    p = np.concatenate(batches)
    if key != "extension":
        expected, widths, step = grid(key, span)
        assert df == step and expected.tobytes() == p.tobytes() and widths.tobytes() == w.tobytes()
    else:
        assert df == 0.0005 / (0.2 * span) and n == int(np.floor(2000 * span)) + 1
        assert np.array_equal(w, grid("long", span)[1])
        assert p.tobytes() == np.array([1 / min(10, 5 + i * df) for i in range(n)]).tobytes()
    assert p[0] == app.RANGES[key][1] and p[-1] >= app.RANGES[key][0]
    assert np.all(np.diff(p) < 0)


def synthetic(seed):
    if seed is None:
        return np.arange(80) * 0.0008, np.arange(80) * 0.12
    rng = np.random.default_rng(seed)
    return np.r_[0.0, np.sort(rng.uniform(0, 0.26, 89)), 0.26], rng.normal(size=91)


@pytest.mark.parametrize("key", app.RANGES)
@pytest.mark.parametrize("seed", [None, 445, 69])
def test_streamed_whole_periodogram_and_all_exact_members(seed, key):
    t, x = synthetic(seed)
    model = app.BoxLeastSquares(t, x)
    saved = worker.bindings()
    n, df, w = app.grid(key, float(t[-1]))
    p = app.periods(key, df, np.arange(n))
    result = model.power(p, w, method="fast", objective="snr", oversample=10)
    k = int(np.argmax(result.power))
    assert np.isfinite(result.power).all()
    ids = np.flatnonzero(result.power == result.power[k])
    masks = np.array(
        [model.transit_mask(t, p[j], result.duration[j], result.transit_time[j]) for j in ids]
    )
    expected = np.column_stack((ids, p[ids], result.transit_time[ids], result.duration[ids]))
    original, _ = audit.fit_band(model, t, x, key, None, limit=41)
    rust, route = audit.fit_band(model, t, x, key, rt, limit=67)
    assert saved == worker.bindings()
    assert rust == original
    assert rust["fields"] == {f: digest(result[f]) for f in SCIENCE}
    assert rust["peak"] == app.peak(result, key, 0) and rust["peak"]["index"] == k
    assert rust["maxima"] == len(ids) and rust["mask"] == digest(masks[0])
    assert rust["masks"] == digest(np.packbits(masks, bitorder="little", axis=1))
    assert zlib.decompress(base64.b64decode(rust["points"])) == expected.astype("<f8").tobytes()
    if seed is None and key == "extension":
        assert len(ids) > 67
    assert route["accepted"] + route["declined"] == route["calls"]
    if sys.platform == "linux" and platform.machine() == "x86_64":
        assert route["accepted"] == route["calls"]


def test_scope_restored_on_input_mutation(monkeypatch):
    saved = worker.bindings()
    t, x = synthetic(7)
    model = app.BoxLeastSquares(t, x)
    original = app.power

    def changed(m, p, w):
        r = original(m, p, w)
        p[1] *= 1.1
        return r

    monkeypatch.setattr(app, "power", changed)
    with pytest.raises(ValueError, match="mutation"):
        audit.fit_band(model, t, x, "short", rt)
    assert saved == worker.bindings()


@pytest.mark.parametrize(
    "failure", ["invalid power", "alias", "input", "period", "fields", "objective", "nan"]
)
def test_audit_rejects_false_matches(failure):
    t, x = synthetic(17)
    model = app.BoxLeastSquares(t, x)
    p = np.linspace(0.04, 0.05, 20)
    w = np.array([0.0005, 0.001])
    r = app.power(model, p, w)
    if failure == "invalid power":
        r.power[1] = np.inf
    if failure == "alias":
        r["depth"] = r.power
    if failure == "input":
        r["period"] = p
    if failure == "period":
        r.period[1] += 1
    if failure == "fields":
        del r["depth"]
    if failure == "objective":
        r["objective"] = "likelihood"
    if failure == "nan":
        r.depth[1] = np.nan
    with pytest.raises(ValueError):
        audit.accumulate({k: hashlib.sha256() for k in SCIENCE}, r, (t, x, p, w))


def test_undefined_storage_excluded_only_at_no_fit_slots():
    t, x = synthetic(17)
    model = app.BoxLeastSquares(t, x)
    p = np.linspace(0.04, 0.05, 20)
    w = np.array([0.0005, 0.001])
    r = app.power(model, p, w)
    r.power[2] = -np.inf
    records = []
    for v in (np.nan, 0.25):
        streams = {k: hashlib.sha256() for k in SCIENCE}
        for key in SCIENCE[2:]:
            r[key][2] = v
        assert audit.accumulate(streams, r, (t, x, p, w)) == 1
        records.append({k: h.hexdigest() for k, h in streams.items()})
    assert records[0] == records[1] and records[0]["power"] == digest(r.power)
    r.power[:] = -np.inf
    assert app.peak(r, "long", 5) is None
    r.power[2] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        app.peak(r, "long", 5)


def test_first_peak_across_ranges():
    left = dict(band="short", power=2.0)
    right = dict(band="long", power=2.0)
    assert app.choose(None, None) is None
    assert app.choose(left, None) is left
    assert app.choose(left, right) is left
    right["power"] = np.nextafter(2.0, 3.0)
    assert app.choose(left, right) is right


def test_paired_order_and_practice_boundaries():
    blocks = []
    for i, star in enumerate(s.STARS):
        items = s.plan(i)
        assert len(items) == 8 and all(v["star"] == star for v in items)
        assert items[0]["through"] == s.YEARS[i % 2]
        assert Counter(v["through"] for v in items) == {2019: 4, 2023: 4}
        for j in (0, 4):
            arms = [v["arm"] for v in items[j : j + 4]]
            assert set(arms) == set(ARMS)
            blocks.append(arms)
    for position in zip(*blocks, strict=True):
        assert sorted(Counter(position).values()) == [3, 3, 4, 4]
    for shard in (-1, 7, True):
        with pytest.raises(ValueError, match="assignment"):
            s.plan(shard)


def test_reader_example_and_worker_select_identical_peaks(monkeypatch):
    t, x = synthetic(2)
    monkeypatch.setattr(app, "observations", lambda *_: (9003.0, t.copy(), x.copy()))
    ref = worker.search("test", 2019, None, False)["science"]
    for rust in (False, True):
        for extend, key in ((False, "standard"), (True, "extended")):
            out = app.run("test", 2019, extend=extend, rust=rust)
            assert out["peak"] == ref[key]
            assert out["trials"] == sum(
                v["count"] for k, v in ref["bands"].items() if extend or k != "extension"
            )


def test_interrupted_journal_keeps_first_error_and_forbids_overwrite(tmp_path, monkeypatch):
    dest = tmp_path / "trial.jsonl"
    attempts = []

    def fail(item, mode, _):
        attempts.append((item, mode))
        raise RuntimeError("failed visit")

    monkeypatch.setattr(s, "machine", lambda: {})
    monkeypatch.setattr(s, "sources", lambda: {})
    monkeypatch.setattr(s, "isolated", lambda: True)
    monkeypatch.setattr(journal, "visit", fail)
    with pytest.raises(RuntimeError, match="failed visit"):
        journal.run(dest, 1, "practice", tmp_path)
    raw = dest.read_bytes()
    entries = [json.loads(line) for line in raw.splitlines()]
    assert [r["kind"] for r in entries] == ["begin", "start", "error"]
    assert entries[-1]["error"] == "RuntimeError" and entries[-1]["index"] == 0
    with pytest.raises(FileExistsError):
        journal.run(dest, 1, "full", tmp_path)
    assert attempts == [(s.plan(1)[0], "practice")] and dest.read_bytes() == raw
