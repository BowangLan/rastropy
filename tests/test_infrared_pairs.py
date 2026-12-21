"""Missing observations, paired denominators and thresholds for the NEWS study."""

import json
import lzma
from collections import defaultdict

import numpy as np
import pytest

from docs.benchmarks.development275.schedule import sha
from docs.benchmarks.development309.run import digest
from docs.benchmarks.infrared_controls import catalog, sample, science, study, verify
from examples import infrared_search as app


def sample_visits():
    # Two matched hosts, one empty field and one with exactly four visits.
    return app.Visits(
        np.array([1, 2, 1 + catalog.OFFSET, 2 + catalog.OFFSET]),
        np.array([0, 2, 6, 6, 10]),
        np.array([200, 300, 200, 300, 400, 500, 200, 300, 400, 500], dtype=float),
        np.full((2, 10), 100.0),
        np.array([range(1, 11), range(11, 21)], dtype=float),
        np.full(10, 3),
    )


def test_zero_and_minimum_length():
    v = sample_visits()
    f = science.fields(v)
    before = [x.copy() for x in f]
    assert f.offsets.tolist() == [0, 0, 4]
    for level in (4, 8):
        injected, starts = science.inject(f, level)
        assert starts == [None, 1]
        np.testing.assert_array_equal(injected.flux[:, [0, 3]], 100.0)
        np.testing.assert_array_equal(
            injected.flux[:, 1:3], 100 + level * np.array([[8.5, 8.5], [18.5, 18.5]])
        )
        for key in ("times", "counts", "parents", "offsets", "errors"):
            assert getattr(injected, key) is getattr(f, key)
    for a, b in zip(before, f, strict=True):
        np.testing.assert_array_equal(a, b)
    with pytest.raises(ValueError):
        science.inject(v, 4)
    with pytest.raises(ValueError):
        science.inject(f, 12)
    with pytest.raises(ValueError):
        science.fields(v._replace(parents=v.parents[::-1]))


def test_keyed_starts_span_interior():
    for n in range(4):
        assert science.first(123, n) is None
    for n in range(4, 28):
        for parent in [1, 1184, 307831]:
            index = science.first(parent, n)
            expected = int(np.random.default_rng([4122026, parent]).integers(1, n - 2))
            assert 1 <= index == expected <= n - 3


def test_overlap_threshold_exhaustive():
    assert not science.overlap(None, 3)
    assert not science.overlap((0, 2), None)
    for n in range(4, 23):
        for a in range(n - 1):
            for b in range(a + 2, n + 1):
                for i in range(1, n - 2):
                    run = set(range(a, b))
                    added = {i, i + 1}
                    assert science.overlap((a, b), i) == (
                        len(run & added) / len(run | added) >= 0.5
                    )
    assert science.overlap((0, 4), 1)
    assert not science.overlap((0, 5), 1)
    assert not science.overlap((0, 2), 1)


@pytest.mark.parametrize("already", [False, True])
def test_missing_control_kept_and_preexisting_peak(already):
    v = sample_visits()
    peak = app.Peak(300.0, 400.0, 300.0, 400.0, 12.0)
    first = app.Prediction(1, 2, False, None)
    second = app.Prediction(2, 4, False, peak)
    empty = app.Prediction(1 + catalog.OFFSET, 0, False, None)
    field = app.Prediction(2 + catalog.OFFSET, 4, False, peak if already else None)
    found = field._replace(peak=peak)
    labels = {1: {"RefTime": 250}, 2: {"RefTime": 260}}
    rows = science.rows(
        v,
        [6, 12, 0, 12],
        [first, second, empty, field],
        {4: [empty, found], 8: [empty, found]},
        labels,
    )
    stats = science.summarize(rows)
    assert stats["counts"]["n"] == 2
    assert stats["counts"]["both_fit"] == stats["counts"]["attempted"] == 1
    assert stats["counts"]["host_near"] == 1  # exactly 90 days
    assert stats["counts"]["field_near"] == int(already)
    assert stats["counts"]["hit4"] == 1 and stats["counts"]["new4"] == int(not already)
    assert stats["intervals"]["hit8"][0] == 0.5
    assert stats["intervals"]["difference"][0] == (0.0 if already else 0.5)
    assert stats["strata"]["0–3"]["n"] == stats["strata"]["4–8"]["n"] == 1
    assert stats["sampling"]["visits"]["signed"]["mean"] == 1
    assert stats["sampling"]["clean"]["absolute"]["mean"] == 3
    assert stats["outcomes"]["neither"] == 1
    with pytest.raises(ValueError, match="parent order"):
        science.summarize(rows[::-1])
    labels[2]["RefTime"] = 259.99
    assert not science.rows(
        v,
        [6, 12, 0, 12],
        [first, second, empty, field],
        {4: [empty, found], 8: [empty, found]},
        labels,
    )[-1]["host_near"]


@pytest.mark.parametrize("yes,n", [(0, 1), (1, 1), (1, 100), (10, 100), (100, 100)])
def test_wilson_by_inverting_score(yes, n):
    lo, hi = science.wilson(yes, n)
    assert 0 <= lo <= yes / n <= hi <= 1
    for bound in (lo, hi):
        assert (yes / n - bound) ** 2 == pytest.approx(
            1.959963984540054**2 * bound * (1 - bound) / n
        )
    with pytest.raises(ValueError):
        science.wilson(2, 1)


def test_recreate_sample_and_detect_reranking(tmp_path):
    all_hosts = catalog.hosts()
    host = next(s for s in all_hosts if catalog.NAME.fullmatch(s.name) and abs(s.dec) < 70)
    a = catalog.Source(host.name, "1", host.ra, host.dec, 13000, 21, 12700, 30, 95000)
    b = a._replace(name="J000000.00+123456.7", ps1="2", dec=host.dec + 0.05)
    fields = defaultdict(list, {host.parent: [a, b]})
    counts, options, pairs = catalog.choose(all_hosts, fields)
    assert len(pairs) == 1
    for key, items in (("selection", counts), ("eligible", options), ("pairs", pairs)):
        (tmp_path / (key + ".csv")).write_bytes(catalog.csv_bytes(items))
    meta = [
        dict(
            file=k,
            centers=len(group),
            request=digest(catalog.request(group)),
            records="e" * 64,
            rows=sum(len(fields[r.parent]) for r in group),
        )
        for k, group in catalog.batches(all_hosts)
    ]
    (tmp_path / "queries.json").write_text(json.dumps(meta))
    assert sample.selection(tmp_path) == pairs
    pairs[0]["cost"] += 1
    (tmp_path / "pairs.csv").write_bytes(catalog.csv_bytes(pairs))
    with pytest.raises(ValueError, match="matching order"):
        sample.selection(tmp_path)


def test_both_catalogs_retain_blank_and_incomplete_data(tmp_path):
    pair = dict(parent=1, control=1 + catalog.OFFSET, ra="45.00000", dec="+58.12345")
    target = sample.targets([pair])[0]
    assert set(target) == {"ParentSamp", "RAJ2000", "DEJ2000"}
    assert target["ParentSamp"] == pair["control"]
    (tmp_path / "pairs.csv").write_bytes(catalog.csv_bytes([pair]))
    data = f"{pair['control']},57982.1,0.1,0,00,AU,1,1,11.3,0.01,,\n".encode()
    table = sample.COLUMNS + data
    queries = [
        dict(file="all000.tbl", n=1, rows=0, matched=0, sha256=digest(b"")),
        dict(file="neo000.tbl", n=1, rows=1, matched=1, sha256=digest(data)),
    ]
    meta = dict(
        queries=queries,
        fields=sample.normalize.FIELDS,
        hosts=sample.INPUT,
        pairs=sha(tmp_path / "pairs.csv"),
        sha256=digest(table),
    )
    (tmp_path / "field.csv.xz").write_bytes(lzma.compress(table))
    (tmp_path / "field.json").write_text(json.dumps(meta))
    values = sample.controls([pair], tmp_path)
    assert len(values) == 1 and values["parent"][0] == pair["control"]
    assert np.isnan(values["w2"][0]) and np.isnan(values["e2"][0])
    queries[1]["matched"] = 0
    (tmp_path / "field.json").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="IDs"):
        sample.controls([pair], tmp_path)


def test_scored_pairs_and_checks():
    plan = study.schedule()
    assert plan[:2] == [(-1, "stock"), (-1, "rust")]
    assert len(plan) == 38
    visits = [
        dict(cpu=20, wall=20, fit_cpu=15, fit_wall=15, kib=1024),
        dict(cpu=10, wall=10, fit_cpu=5, fit_wall=5, kib=2048),
    ]
    rounds = [{k: visits[i // 2].copy() for i, k in enumerate(study.ARMS)} for _ in range(8)]
    assert verify.costs(rounds)["cpu"]["ratio"] == (2, 2, 2)
    assert verify.costs(rounds)["fit_wall"]["decision"] == "Faster"
    rounds[0]["repeat"]["cpu"] = 30
    rounds[1]["repeat"]["cpu"] = 30
    rounds[2]["repeat"]["cpu"] = 30
    assert verify.costs(rounds)["cpu"]["decision"] == "Withheld"
    with pytest.raises(ValueError):
        verify.costs(rounds[:7])
    with pytest.raises(ValueError, match="journal size"):
        verify.journal(b"{}\n")


def test_all_decisions_replay_before_reading_a_light_curve():
    folder = sample.HERE
    matches = sample.selection()
    decisions = sample.rows(folder, "selection")
    assert {
        k: sum(r["status"] == k for r in decisions) for k in {r["status"] for r in decisions}
    } == {
        "paired": 582,
        "name": 147,
        "quality": 10,
        "no-neighbor": 84,
    }
    assert len(matches) == len({r["name"] for r in matches}) == 582
    assert sum(int(row["available"]) for row in decisions) == 7224
    assert sum(int(row["field"]) for row in decisions) == 89980
    assert len(json.loads((folder / "queries.json").read_bytes())) == 117
    hosts = {r["host"] for r in decisions}
    keys = []
    for record in matches:
        assert record["name"] not in hosts
        assert record["control"] == record["parent"] + catalog.OFFSET
        assert 30e6 <= record["distance_uas"] <= 600e6
        keys.append(record["parent"])
    assert keys == sorted(set(keys))
    groups = list(sample.batches(matches))
    assert len(groups) == 47
    for table in ("all", "neo"):
        ids = [r["ParentSamp"] for kind, _, part in groups if kind == table for r in part]
        assert ids == [k + catalog.OFFSET for k in keys]


def test_all_exposure_batches_aligned_to_the_selected_sky_positions():
    doc = json.loads((sample.HERE / "field.json").read_bytes())
    assert doc["pairs"] == sha(sample.HERE / "pairs.csv")
    assert doc["hosts"] == sample.INPUT
    raw = lzma.decompress((sample.HERE / "field.csv.xz").read_bytes())
    assert (
        digest(raw)
        == doc["sha256"]
        == "cb67d5016fa3fd42da7fa95a761d0b3cb124897e7376d1a2b45322332d2260c9"
    )
    assert raw.count(b"\n") == 215_550 and raw.startswith(sample.COLUMNS)
    for prefix, count, total in (("all", 10, 23380), ("neo", 37, 192169)):
        subset = [r for r in doc["queries"] if r["file"].startswith(prefix)]
        assert len(subset) == count
        assert sum(r["rows"] for r in subset) == total
        assert sum(r["n"] for r in subset) == 582
        assert all(r["matched"] == r["n"] for r in subset)
