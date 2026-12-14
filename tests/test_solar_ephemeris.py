"""Check the follow-up experiment with synthetic data and injected journal errors."""

import sys
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy

import numpy as np
import pytest
from astropy.coordinates import get_sun
from astropy.utils import iers

import rastropy
from benchmarks import solar_ephemeris as study
from rastropy.coordinates import get_sun as direct


def test_balanced_blocks():
    plan = study.jobs()
    assert len(plan) == 183 and plan[:3] == [[-1, k] for k in "ABC"]
    for i in range(3, len(plan), 18):
        orders = ["".join(k for t, k in plan[j : j + 3]) for j in range(i, i + 18, 3)]
        assert len(set(orders)) == 6
        for pos in zip(*orders, strict=True):
            assert Counter(pos) == Counter("AABBCC")


@pytest.fixture
def records(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    monkeypatch.setattr(study, "N", 8192)
    monkeypatch.setattr(study, "BLOCKS", 1)
    path = tmp_path / "mock.parquet"
    pq.write_table(pa.table({"mjd": np.resize(np.arange(117) * 0.01 + 57000, study.N)}), path)
    with iers.conf.set_temp("auto_download", False):
        _, expected = study.trial(path, study.N, get_sun, nullcontext)
        with rastropy.capture_dispatch() as calls:
            _, actual = study.trial(path, study.N, direct, rastropy.accelerate_time_scales)
    assert expected == actual
    rows = []
    src = study.snapshots.digest([study.sha(study.__file__), study.obs.code()])
    for job in study.jobs():
        rows.append(
            dict(
                job=job,
                output=deepcopy(expected),
                identity=["fixture"],
                source=src,
                input=study.INPUT,
                native="a" * 64 if job[1] == "C" else None,
                ns=10 if job[1] == "C" else 1200,
                peak_kib=10,
                routes=[[*k, v] for k, v in calls.items()] if job == [-1, "C"] else [],
            )
        )
    return rows


def test_end_to_end_admission(records):
    routes = records[2]["routes"]
    assert ["coordinates.get_sun", "rust", "distinct TDB dates", 1] in routes
    # The scale accelerator explicitly admits CPython 3.12 only. A portable
    # run must agree scientifically and fail performance admission on fallback.
    if sys.version_info[:2] == (3, 12):
        assert study.summary(records)["passes"]
    else:
        assert not any(route[0] == "time.scale" for route in routes)
        with pytest.raises(ValueError, match="missing dispatch"):
            study.summary(records)


def test_synthetic_controls(records):
    rows = records
    # This fixture tests the journal independently of the local interpreter.
    rows[2]["routes"] = [
        ["coordinates.get_sun", "rust", "distinct TDB dates", 1],
        ["time.scale", "rust", "utctdb", 1],
    ]
    assert study.summary(rows)["passes"]
    with pytest.raises(ValueError, match="incomplete"):
        study.summary(rows[:-1])
    damaged = deepcopy(rows)
    damaged[-1]["output"]["columns"][1][-1] = "b" * 64
    with pytest.raises(ValueError, match="output"):
        study.summary(damaged)
    damaged = deepcopy(rows)
    damaged[2]["routes"] = []
    with pytest.raises(ValueError, match="dispatch"):
        study.summary(damaged)
    for row in rows:
        if row["job"][1] == "B":
            row["ns"] *= 2
    assert not study.summary(rows)["passes"]
