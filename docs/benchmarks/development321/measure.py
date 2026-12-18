"""One matched ZTF size per host, one fresh interpreter per visit."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development275"))

from schedule import ROOT, host, orders, require, sha  # noqa: E402
from worker import ARMS, HERE, INPUT, TIERS  # noqa: E402

FILES = (
    "rust/src/nan_segmented.rs",
    "rust/src/grouped_f32.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/table/grouped.py",
    "src/rastropy/table/lightcurve.py",
    "src/rastropy/_table_scope.py",
    "Cargo.lock",
    "uv.lock",
    ".github/workflows/ztf-scatter.yml",
)
ROUTES = {
    "current": {"table.group_by|rust|": 1, "table.groups.aggregate|rust|nanstd": 1},
    "packed": {"table.lightcurves.aggregate|rust|nanstd": 1},
}


def sources():
    paths = [ROOT / k for k in FILES] + [HERE / k for k in ("worker.py", "measure.py", "METHOD.md")]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def validate(row, stock, arm, native, warm):
    require(row["arm"] == arm, "role")
    require(row["binary"] == (native if arm in ROUTES else None), "import isolation")
    require(row["calls"] == (ROUTES.get(arm, {}) if warm else {}), "routes")
    require(row["versions"] == dict(astropy="7.2.4", numpy="2.5.5", pyarrow="23.0.0"), "versions")
    require(row["data"] == stock["data"], "source data")
    canonical = dict(stock["observed"])
    if arm == "packed":
        canonical.pop("grouped")
    require(canonical == row["observed"], "state or product")
    require(set(row["ns"]) == {"callback", "group", "read", "write", "total"}, "clocks")
    for pair in row["ns"].values():
        require(len(pair) == 2 and all(type(x) is int and x > 0 for x in pair), "clock values")
    for clock in (0, 1):
        times = {k: t[clock] for k, t in row["ns"].items()}
        require(times.pop("total") > sum(times.values()), "entry and timing bounds")
    require(row["peak_kib"] > 0, "peak")


def run(path, tier, output):
    require(tier in TIERS and sha(path) == INPUT, "tier or input")
    (binary,) = (ROOT / "src/rastropy").glob("_native*.so")
    doc = dict(
        host=host(),
        run=os.getenv("GITHUB_RUN_ID"),
        native=sha(binary),
        tier=tier,
        input=INPUT,
        sources=sources(),
        records=[],
    )
    stock = None
    for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
        rows = {}
        for arm in order:
            with tempfile.TemporaryDirectory() as tmp:
                command = [
                    sys.executable,
                    "-sB",
                    str(HERE / "worker.py"),
                    str(path),
                    tier,
                    arm,
                    str(Path(tmp) / "candidates.ecsv"),
                    "warm" if not i else "timed",
                ]
                row = json.loads(subprocess.check_output(command, cwd=tmp))
            if stock is None:
                stock = row
            validate(row, stock, arm, doc["native"], i == 0)
            rows[arm] = row
        doc["records"].append(dict(order=order, arms=rows))
        output.write_text(json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
        print(tier, i, order, stock["data"]["sources"], "sources", flush=True)
    require(
        sha(path) == INPUT and sha(binary) == doc["native"] and sources() == doc["sources"],
        "unchanged",
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]))
