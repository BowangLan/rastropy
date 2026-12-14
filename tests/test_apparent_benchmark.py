"""Audit paired measurements using real small calculations and controlled timers."""

import json
from copy import deepcopy

import numpy as np
import pytest
from astropy.utils import iers

import rastropy as r
from benchmarks import apparent_benchmark as bench


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    n = bench.SIZES["medium"]
    path = tmp_path_factory.mktemp("exposures") / "example.parquet"
    pq.write_table(
        pa.table(
            {
                "ra": np.linspace(40.0, 49.0, n),
                "dec": np.linspace(5.0, 9.0, n),
                "mjd": np.resize(57000.0 + np.arange(32) / 86400, n),
            }
        ),
        path,
        row_group_size=171,
    )
    outputs, routes = {}, {}
    with iers.conf.set_temp("auto_download", False):
        for role in "ACL":
            with r.capture_dispatch() as calls:
                outputs[role] = bench.trial(path, n, role)
                routes[role] = sorted([*k, count] for k, count in calls.items())
    rows = []
    identity = ["test"]
    code = bench.code()
    for job in bench.jobs("medium"):
        _, turn, role = job
        ref = "A" if role == "B" else role
        ns = dict(A=10000, B=10000, C=100, L=101)[role]
        rows.append(
            dict(
                **{**outputs[ref], "ns": dict(total=ns, transform=ns // 2, cpu=ns - 1)},
                job=job,
                input=bench.catalog.CELLS[0][2],
                identity=identity,
                runner=code,
                native=None if role in "AB" else "1" * 64,
                routes=routes[ref] if turn < 0 else [],
                peak_kib=10000,
            )
        )
    return json.loads(json.dumps(rows))


def test_screen_only_counts_whole_task(records):
    summary = bench.summary(records, "medium")
    assert summary["workers"] == 35 and summary["total"]["control_ci"] == [1, 1]
    assert summary["total"]["C"]["clears_threshold"]
    assert not summary["total"]["L"]["clears_threshold"]
    assert not summary["cpu"]["C"]["clears_threshold"]
    assert not summary["transform"]["C"]["clears_threshold"]
    unstable = deepcopy(records)
    for row in unstable:
        if row["job"][2] == "B":
            row["ns"]["total"] *= 2
    report = bench.summary(unstable, "medium")
    assert not report["total"]["stable"]
    assert not report["total"]["C"]["clears_threshold"]


@pytest.mark.parametrize(
    "kind",
    [
        "source",
        "input",
        "runtime",
        "native",
        "peak",
        "order",
        "timing",
        "instrumented",
        "missing",
        "callback",
        "separation",
        "time",
        "identity",
        "angle",
        "stock",
        "empty",
    ],
)
def test_reject_corruption(records, kind):
    rows = deepcopy(records)
    row = rows[-1]
    if kind == "source":
        row["runner"] = "f" * 64
    elif kind == "input":
        row["input"] = "a" * 64
    elif kind == "runtime":
        row["identity"][0] = "other build"
    elif kind == "native":
        rows[2]["native"] = "2" * 64
    elif kind == "peak":
        row["peak_kib"] = 0
    elif kind == "order":
        rows[5], rows[4] = rows[4], rows[5]
    elif kind == "timing":
        row["ns"]["transform"] = row["ns"]["total"]
    elif kind == "instrumented":
        row["routes"] = rows[1]["routes"]
    elif kind == "missing":
        rows.pop()
    elif kind == "callback":
        rows[1]["routes"].remove(bench.catalog.ROUTE)
    elif kind == "separation":
        row["output"]["separation"][-1] = "b" * 64
    elif kind == "time":
        row["output"]["time"]["cache"].clear()
    elif kind == "identity":
        rows[2]["types"] = rows[0]["types"]
    elif kind == "angle":
        row["output"]["apparent"][2][0][1][-1] = "e" * 64
    elif kind == "stock":
        rows[0]["native"] = rows[2]["native"]
    else:
        rows.clear()
    with pytest.raises(ValueError):
        bench.validate(rows, "medium")


def test_refuse_overwrite(tmp_path):
    path = tmp_path / "data"
    path.write_text("original")
    import os

    with pytest.raises(FileExistsError):
        bench.run(tmp_path, path, "large", next(iter(os.sched_getaffinity(0))))
    assert path.read_text() == "original"
