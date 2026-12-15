"""Independent measurement checks and science comparators for masked photometry."""

import hashlib
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

import numpy as np
import pytest

from benchmarks import quality_catalog as q
from docs.benchmarks.development274 import report


@pytest.mark.parametrize("tier", q.TIERS)
def test_position_and_neighbor_balance(tier):
    schedule = list(q.schedule(tier))
    assert schedule[:4] == [(0, k) for k in q.ARMS]
    assert len(schedule) == 4 * (q.ROUNDS + 1)
    for i in range(1, q.ROUNDS + 1, 4):
        block = [[key for n, key in schedule if n == j] for j in range(i, i + 4)]
        for row in (*block, *zip(*block, strict=True)):
            assert Counter(row) == Counter(q.ARMS)
        pairs = Counter(p for row in block for p in pairwise(row))
        assert pairs == Counter(permutations(q.ARMS, 2))


def test_paired_rounds_control_and_lower_bound():
    base = np.array([1, 4, 2, 4, 3, 1, 8, 3, 5, 6, 7, 3]) * 10**9
    r = report.ratios([base, base, base / 100, base / 50])
    assert r["A/C"] == [100, 100, 100]
    assert r["C/D"] == [0.5, 0.5, 0.5]
    assert report.decision(r, "A/C") == "100×"
    assert report.decision(r, "A/D") == "gain"
    assert report.decision(r, "C/D") == "gain unconfirmed"
    r["A/C"] = [99.99, 101, 105]
    assert report.decision(r, "A/C") == "gain"
    r["A/B"] = [0.95, 1, 1.05]
    assert report.decision(r, "A/C") == "gain"
    r["A/B"] = [0.94999, 1, 1.05]
    assert report.decision(r, "A/C") == "inconclusive"
    with pytest.raises(ValueError, match="samples"):
        report.ratios([base, base, base, 0 * base])


def test_readers_agree_on_real_buffers_and_cut(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    from docs.benchmarks.development274 import regions

    path = tmp_path / "survey.parquet"
    n = 256
    ids = np.arange(n, dtype="i8")[::-1]
    lengths = np.full(n, 24, dtype="i8")
    offsets = pa.array(np.arange(n + 1, dtype="i4") * 24)
    t = np.linspace(55000, 56000, n * 24)
    mag = np.arange(n * 24, dtype="f4")
    err = np.ones(n * 24, dtype="f4")
    flags = np.zeros(n * 24, dtype="i4")
    flags.reshape(n, 24)[:, 0:4] = 1
    err[10] = 0
    mag.view("u4")[48] = 0x7FC01234
    mag.view("u4")[72] = 0x80000000
    nested = pa.StructArray.from_arrays(
        [pa.ListArray.from_arrays(offsets, pa.array(x)) for x in (t, mag, err, flags)],
        names=list(q.FIELDS),
    )
    pq.write_table(pa.table(dict(objectid=ids, nepochs=lengths, lightcurve=nested)), path)
    a, raw = q.projected(path, n)
    b, raw2 = q.masked_reader(path, n)
    assert raw == raw2 == n * 24 and len(a) == (n - 1) * 24
    assert q.original.state(a) == q.original.state(b)
    assert a["mag"].mask.sum() == 4 * (n - 1)
    assert np.asarray(b["mag"]).view("u4")[24] == 0x7FC01234
    assert np.asarray(b["mag"]).view("u4")[48] == 0x80000000
    with pq.ParquetFile(path) as f:
        oracle = regions.oracle(next(f.iter_batches(batch_size=n)))
    test = regions.read_lightcurves(path, minimum=20, masked=True)
    assert regions.compare(oracle, test, hashlib.sha256()) == 1
    test.values.mask[1] = False
    with pytest.raises(AssertionError):
        regions.compare(oracle, test, hashlib.sha256())
    with pytest.raises(ValueError, match="incomplete prefix"):
        q.projected(path, n + 1)


def test_reject_mistimed_or_misrouted_runs():
    plan = dict(native="native", versions=["python", "astropy", "numpy", "pyarrow"])
    stock = q.oracle("medium")
    rows = [
        dict(
            tier="medium",
            arm=k,
            index=i,
            native="native" if k in q.RUST else None,
            dispatch=deepcopy(q.ROUTES[k]),
            versions=plan["versions"],
            warnings=[],
            scientific=deepcopy(stock),
            elapsed_ns=100,
            setup_ns=10,
            read_ns=20,
            group_ns=30,
            callbacks_ns=30,
            select_ns=10,
            cpu_ns=99,
            rss_kib=10,
        )
        for i, k in q.schedule("medium")
    ]

    def check(rs):
        return report.summarize(rs, plan, "medium")

    assert check(rows)["counts"]["masked"] == 8991
    for index, edits in (
        (0, dict(read_ns=21)),
        (1, dict(native="native")),
        (3, dict(dispatch=q.BASE)),
        (2, dict(dispatch=q.ROUTES["reader"])),
        (8, dict(warnings=["bad"])),
        (-1, dict(versions=[])),
        (-1, dict(rss_kib=0)),
    ):
        changed = deepcopy(rows)
        changed[index].update(edits)
        with pytest.raises(ValueError):
            check(changed)
    with pytest.raises(ValueError, match="trial count"):
        check(rows[:-1])
    with pytest.raises(ValueError, match="order"):
        check(rows[::-1])
    rows[-1]["scientific"]["summaries"]["mad_std"] = "wrong"
    with pytest.raises(ValueError, match="drift"):
        check(rows)


def test_archived_study_and_corruption(tmp_path, monkeypatch):
    import shutil

    plan, data = report.load()
    assert plan["tiers"] == list(q.TIERS) == list(data)
    report.chart(data, False)
    assert (report.HERE / "REPORT.md").read_text() == "\n".join(report.report(plan, data)) + "\n"
    altered = deepcopy(data)
    altered["medium"]["ratios"]["A/B"][0] += 0.00001
    with pytest.raises(ValueError, match="chart drift"):
        report.chart(altered, False)
    dest = tmp_path / "copy"
    shutil.copytree(report.JOBS, dest)
    monkeypatch.setattr(report, "JOBS", dest)
    assert report.verify_plan(dest) == plan
    with (dest / "super.jsonl").open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="raw observations"):
        report.verify_plan(dest)
    with (dest / "SHA256SUMS").open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="archive membership"):
        report.verify_plan(dest)


def test_complete_survey_provenance_and_counts():
    import json

    from docs.benchmarks.development274 import verify_catalog as check

    plan = report.verify_plan(report.JOBS)
    regions = json.loads((report.HERE / "regions.json").read_text())
    whole = json.loads((report.HERE / "whole.json").read_text())
    totals = check.load()
    assert totals["objects"] == 4_339_839
    assert totals["raw"] == 141_402_787 and totals["good"] == 117_054_798
    assert whole["sources"] == 195_600
    for name in ("good", "raw", "row_groups", "rust_groups", "objects"):
        r = deepcopy(regions)
        r["files"][2][name] -= 1
        with pytest.raises(ValueError):
            check.check(r, whole, plan)
    for name in ("raw", "good", "visits", "masked", "sources"):
        c = deepcopy(whole)
        c[name] -= 1
        with pytest.raises(ValueError):
            check.check(regions, c, plan)
    for name in ("native", "script", "comparator", "stock", "tile", "dispatch", "versions"):
        with pytest.raises(ValueError):
            check.check(regions, dict(whole, **{name: None}), plan)
    whole["batches"][-1]["fits"] = "0" * 64
    with pytest.raises(ValueError, match="stock batch"):
        check.check(regions, whole, plan)
