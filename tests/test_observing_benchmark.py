"""Exercise the observing measurements offline and reject damaged journals."""

from copy import deepcopy

import numpy as np
import pytest

import rastropy
from benchmarks import observing as bench
from benchmarks import observing_schedule as tutorial


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    path = tmp_path_factory.mktemp("survey") / "small.parquet"
    n = bench.SIZES["medium"]
    pq.write_table(
        pa.table(
            {
                "ra": np.linspace(43, 46, n),
                "dec": np.linspace(0, 2, n),
                "mjd": np.tile(56700 + np.arange(32) * 0.001, n // 32),
            }
        ),
        path,
        row_group_size=73,
    )
    _, ref = bench.elongations(path, n)
    routes = {}
    for role in "CD":
        with rastropy.capture_dispatch() as calls:
            _, out = bench.elongations(
                path, n, rastropy.accelerate_observing, rastropy.accelerate_time_scales, role == "D"
            )
        assert ref == out
        routes[role] = sorted([*key, count] for key, count in calls.items())
    rows = []
    for job in bench.jobs("medium"):
        _, turn, role = job
        rows.append(
            dict(
                job=job,
                runner=bench.code(),
                identity=["test"],
                native="d" * 64 if role in "CD" else None,
                input=bench.DATA[bench.WISE][0],
                output=deepcopy(ref),
                ns=dict(total=10000 if role != "C" else 80, get_sun=50),
                peak_kib=10,
                routes=routes.get(role, []) if turn == -1 else [],
            )
        )
    return rows


def test_complete_rounds_and_noisy_control(catalog):
    summary = bench.summary(catalog, "medium")
    assert summary["total"]["C"]["clears_threshold"]
    assert not summary["total"]["D"]["clears_threshold"]
    assert summary["total"]["C"]["ratio_ci"] == [125, 125]
    assert not summary["get_sun"]["C"]["clears_threshold"]
    rows = deepcopy(catalog)
    for row in rows:
        if row["job"][-1] == "B":
            row["ns"]["total"] *= 2
    assert not bench.summary(rows, "medium")["total"]["C"]["clears_threshold"]


def test_order_balance():
    from collections import Counter

    orders = bench.SURVEY_ORDERS
    assert len(orders) == 8
    for position in zip(*orders, strict=True):
        assert Counter(position) == Counter("AABBCCDD")
    pairs = Counter(a + b for order in orders for a, b in zip(order, order[1:]))
    assert pairs == {a + b: 2 for a in "ABCD" for b in "ABCD" if a != b}


@pytest.mark.parametrize(
    "key",
    [
        "job",
        "runner",
        "input",
        "native",
        "stock",
        "cpu",
        "peak",
        "timing",
        "route",
        "skip",
        "extra",
        "warning",
        "angle",
        "time",
        "frame",
        "epochs",
    ],
)
def test_damaged_journal(catalog, key):
    rows = deepcopy(catalog)
    row = rows[1]
    out = row["output"]
    if key == "job":
        rows[2], rows[3] = rows[3], rows[2]
    elif key in ("runner", "input", "native"):
        row[key] = "a" * 64
    elif key == "stock":
        rows[0]["native"] = "a" * 64
    elif key == "cpu":
        row["identity"] = ["other"]
    elif key == "peak":
        row["peak_kib"] = False
    elif key == "timing":
        row["ns"]["total"] = 5
    elif key == "route":
        row["routes"] = []
    elif key == "skip":
        rows.pop()
    elif key == "extra":
        rows.append(row)
    elif key == "warning":
        out["warnings"].append(["UserWarning", "modified"])
    elif key == "angle":
        out["separation"][-1] = "e" * 64
    elif key == "time":
        out["tdb"]["jd"][1][0] = "a" * 64
    elif key == "frame":
        out["sun"][2][0][1][-1] = "c" * 64
    elif key == "epochs":
        out["epochs"] += 1
    with pytest.raises(ValueError):
        bench.summary(rows, "medium")


def test_only_pinned_code_is_executable():
    with pytest.raises(ValueError, match="tutorial digest"):
        tutorial.statements(b">>> 1+1", True)


def test_schedule_checks_pixels_within_order_and_curves_across_orders():
    h = "a" * 64
    labels = ["Deneb", "M13", "Transitions"]
    out = dict(
        steps=45,
        failure=[322, "NameError", "name 'prior_schedule' is not defined"],
        schedules=[["Scheduler", 13, 6, h]] * 3,
        tables=[h] * 3,
        caches=[[413, h], [6, h]],
        constraints=[1755, h],
        scores=[2, h],
        displays=[7, h],
        warnings=[68, h],
        figures=[[labels, h, h], [labels, h, h]],
    )
    pixels = {}
    first = bench.check_schedule(out, False, pixels)
    out["figures"][1][1] = "b" * 64
    with pytest.raises(ValueError, match="different pixels"):
        bench.check_schedule(out, False, pixels)
    out["figures"][1][0] = ["M13", "Deneb", "Transitions"]
    assert bench.check_schedule(out, False, pixels) == first
    out["figures"][1][2] = "b" * 64
    assert bench.check_schedule(out, False, pixels) != first
    out["failure"] = None
    with pytest.raises(ValueError, match="failure"):
        bench.check_schedule(out, False, pixels)


def test_measurement_requires_new_output(tmp_path):
    path = tmp_path / "existing.jsonl"
    path.write_text("partial")
    cpu = next(iter(bench.os.sched_getaffinity(0)))
    with pytest.raises(FileExistsError):
        bench.run(tmp_path, path, "medium", cpu)
    assert path.read_text() == "partial"
