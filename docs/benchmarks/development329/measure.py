"""ZTF DR24 peak-to-peak magnitude with missing visits, one process per observation."""

import gc
import json
import os
import resource
import subprocess
import sys
import tempfile
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pyarrow as pa
from astropy.table import Table
from astropy.table.groups import ColumnGroups, TableGroups

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.development321.worker import (
    ARMS,
    INPUT,
    META,
    TIERS,
    clock,
    read,
    stamp,
    state,
)

HERE = Path(__file__).resolve().parent
ATTRS = dict(unit="mag", description="ZTF magnitude", format=".7g")
FILES = (
    "rust/src/nan_segmented.rs",
    "rust/src/lib.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/table/grouped.py",
    "src/rastropy/table/lightcurve.py",
    "src/rastropy/_table_scope.py",
    "Cargo.lock",
    "uv.lock",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development321/worker.py",
    ".github/workflows/ztf-range.yml",
    "docs/benchmarks/development329/measure.py",
    "docs/benchmarks/development329/METHOD.md",
)
ROUTES = {
    "current": {
        "table.group_by|rust|": 1,
        "table.groups.aggregate|rust|nanmin": 1,
        "table.groups.aggregate|rust|nanmax": 1,
    },
    "packed": {
        "table.lightcurves.aggregate|rust|nanmin": 1,
        "table.lightcurves.aggregate|rust|nanmax": 1,
    },
}


def sources():
    return {k: sha(ROOT / k) for k in FILES}


def visit(path, tier, arm, output, warm):
    rt = binary = None
    if arm in ROUTES:
        import rastropy as rt
        from rastropy import _native
        from rastropy.table.lightcurve import LightCurves

        binary = sha(Path(_native.__file__))
    else:
        require("rastropy" not in sys.modules, "stock import")
    bindings = Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate
    log = rt.capture_dispatch() if warm and rt else nullcontext()
    gc.collect()
    with warnings.catch_warnings(record=True) as caught, log as calls:
        warnings.simplefilter("always")
        start = clock()
        with rt.accelerate_tables(aggregate=True) if arm == "current" else nullcontext():
            entered = clock()
            ids, sizes, values, raw, good = read(path, TIERS[tier])
            loaded = clock()
            if arm == "packed":
                curves = LightCurves(ids, sizes, values, raw, good)
                grouped = clock()
                lower = curves.aggregate(np.nanmin, meta=META, **ATTRS)
                split = clock()
                upper = curves.aggregate(np.nanmax, meta=META, **ATTRS)
            else:
                t = Table({"objectid": np.repeat(ids, sizes), "mag": values}, meta=META)
                for name, val in ATTRS.items():
                    setattr(t["mag"], name, val)
                g = t.group_by("objectid")
                grouped = clock()
                lower = g.groups.aggregate(np.nanmin)
                split = clock()
                upper = g.groups.aggregate(np.nanmax)
            reduced = clock()
            scores = upper.copy()
            scores["mag"] -= lower["mag"]
            scores["mag"].description = "Peak-to-peak magnitude"
            selected = scores[scores["mag"] >= 0.5]
            selected.write(output, format="ascii.ecsv")
        end = clock()
    require(not caught, "unexpected warning")
    require(bindings == (Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate), "scope")
    if not rt:
        require("rastropy" not in sys.modules, "stock contamination")
    # A separate vectorized oracle over input-order list offsets, outside the timed region.
    order = np.argsort(ids, kind="stable")
    starts = sizes.cumsum() - sizes
    keys = ids[order]
    require(np.all(keys[1:] > keys[:-1]), "duplicate source")
    lo = np.fmin.reduceat(values, starts)[order]
    hi = np.fmax.reduceat(values, starts)[order]
    delta = hi - lo
    keep = delta >= 0.5
    require(np.isfinite(delta).all() and keep.any(), "selection")
    observed = {"file": sha(output)}
    for label, table, expected, indices in (
        ("min", lower, lo, keys),
        ("max", upper, hi, keys),
        ("range", scores, delta, keys),
        ("selected", selected, delta[keep], keys[keep]),
    ):
        require(stamp(table["objectid"]) == stamp(indices), label + " IDs")
        require(stamp(table["mag"]) == stamp(expected), label + " values")
        require(not np.shares_memory(table["mag"], values), "input alias")
        observed[label] = state(table)
    if arm != "packed":
        require(np.array_equal(np.diff(g.groups.indices), sizes[order]), "partition")
        observed["grouped"] = dict(
            data=state(g), edges=stamp(g.groups.indices), keys=stamp(g.groups.keys["objectid"])
        )
    clocks = dict(
        total=(start, end),
        read=(entered, loaded),
        group=(loaded, grouped),
        minimum=(grouped, split),
        maximum=(split, reduced),
        write=(reduced, end),
    )
    return dict(
        arm=arm,
        binary=binary,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        ns={k: [b[0] - a[0], b[1] - a[1]] for k, (a, b) in clocks.items()},
        data=dict(
            input=[stamp(a) for a in (ids, sizes, values)],
            raw=raw,
            good=good,
            sources=len(ids),
            visits=len(values),
            missing=int(np.isnan(values).sum()),
            longest=int(sizes.max()),
            retained=len(selected),
        ),
        observed=observed,
        calls={"|".join(k): v for k, v in (calls or {}).items()},
        versions=dict(astropy=astropy.__version__, numpy=np.__version__, pyarrow=pa.__version__),
    )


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
    require(set(row["ns"]) == {"minimum", "maximum", "group", "read", "write", "total"}, "clocks")
    for pair in row["ns"].values():
        require(len(pair) == 2 and all(type(x) is int and x > 0 for x in pair), "clock values")
    for clock_id in (0, 1):
        times = {k: t[clock_id] for k, t in row["ns"].items()}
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
                    str(HERE / "measure.py"),
                    str(path),
                    tier,
                    str(Path(tmp) / "range.ecsv"),
                    arm,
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
    path, tier, output, *worker = sys.argv[1:]
    if worker:
        arm, phase = worker
        print(
            json.dumps(visit(Path(path), tier, arm, Path(output), phase == "warm"), allow_nan=False)
        )
    else:
        run(Path(path).resolve(), tier, Path(output))
