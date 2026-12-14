"""Small offline equivalents of the public six-cell comparison."""

import json
from copy import deepcopy

import numpy as np
import pytest
from astropy.utils import iers

import rastropy as r
from benchmarks import gcrs_catalog as g


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    folder = tmp_path_factory.mktemp("apparent")
    path = folder / "catalog.parquet"
    n = 1024
    pq.write_table(
        pa.table(
            {
                "ra": np.linspace(0.0, 359.0, n),
                "dec": np.linspace(-89.9, 90.0, n),
                "mjd": 57000.0 + np.arange(n) % 5,
            }
        ),
        path,
        row_group_size=81,
    )
    rows = []
    for arm in ("stock", "local"):
        local = arm == "local"
        with iers.conf.set_temp("auto_download", False), r.capture_dispatch() as calls:
            names, output = g.calculate(path, local)
        routes = sorted([*key, count] for key, count in calls.items())
        rows.append(
            dict(
                job=[0, arm],
                runner=g.fingerprint(),
                identity=["test"],
                native="b" * 64 if local else None,
                input="a" * 64,
                types=names,
                output=output,
                routes=routes,
            )
        )
    return json.loads(json.dumps(rows))


@pytest.fixture
def records(samples, monkeypatch):
    monkeypatch.setattr(g, "CELLS", [(1024, 5, "a" * 64)])
    monkeypatch.setattr(g, "JOBS", g.JOBS[:2])
    return deepcopy(samples)


def test_identical_science_with_declared_subclass_identity(records):
    before = deepcopy(records)
    g.audit(records)
    assert records == before
    assert records[0]["types"] != records[1]["types"]
    assert records[0]["output"]["apparent"] == records[1]["output"]["apparent"]


@pytest.mark.parametrize(
    "change",
    [
        "directions",
        "epoch",
        "cache",
        "time",
        "class",
        "warning",
        "alias",
        "routes",
        "source",
        "order",
        "stock",
        "truncated",
        "duplicate",
        "both",
    ],
)
def test_reject_invalid(records, change):
    ref, row = records
    out = row["output"]
    if change == "directions":
        out["apparent"][2][0][1][-1] = "0" * 64
    elif change == "epoch":
        out["epochs"] += 1
    elif change == "cache":
        out["time"]["cache"]["scale"] = []
    elif change == "time":
        out["tdb"]["class"] = ref["output"]["tdb"]["class"]
    elif change == "class":
        row["types"][5] = ref["types"][5]
    elif change == "warning":
        out["warnings"].append(["RuntimeWarning", "invalid"])
    elif change == "alias":
        out["alias"][0] = False
    elif change == "routes":
        row["routes"].remove(g.ROUTE)
    elif change == "source":
        row["runner"] = "0" * 64
    elif change == "order":
        records.reverse()
    elif change == "stock":
        ref["native"] = row["native"]
    elif change == "truncated":
        records.pop()
    elif change == "duplicate":
        records.append(row)
    else:
        for item in records:
            item["output"]["catalog"][2][0][1][-1] = ""
    with pytest.raises(ValueError):
        g.audit(records)
