"""Run the notebook in 24 sequential workers after matching two untimed audits."""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from schedule import HERE, ROOT, host, orders, require, sha

ORDER = orders(("stock", "repeat", "density", "grid"), 1, True)
DIAGNOSTIC = "You must install the tqdm library to use progress indicators with emcee"
WORKER = HERE / "consumer" / "chain.py"
REPLAY = HERE.parent / "development264/lensing/replay.py"
NOTEBOOK = "5261c41a7ebe1ccf50865a741bf3daeb326c32fdd09a67132a3c5c5cf109ab6c"


def validate(row, arm, meta, audit=False):
    ref = meta["stock"]
    require(row.keys() == ref.keys(), "worker keys")
    require(row["backend"] == arm and row["audit"] is audit, "arm")
    for field in ("lock", "runner", "program", "notebook", "python", "versions", "observed"):
        require(row[field] == ref[field], field)
    require(row["grids"] == (ref["grids"] if audit else {}), "grid observations")
    if not audit:
        require(row["cpus"] == meta["host"]["cpus"], "affinity")
    enabled = arm in ("density", "grid")
    require(row["native"] == (meta["binary"] if enabled else None), "native extension")
    counts = dict(hits=ref["grids"]["count"], fallbacks=0, restored=True)
    density = dict(**counts, active=False, searches=1)
    require(row["density"] == (density if enabled else None), "density dispatch")
    require(row["grid"] == (counts if arm == "grid" else None), "grid dispatch")
    times = [row[key + "_ns"] for key in ("mock", "sample", "draw")]
    require(
        all(type(t) is int and t > 0 for t in times) and sum(times) == row["total_ns"], "elapsed"
    )
    require(0 < row["cpu_s"] < float("inf") and row["rss_kib"] > 0, "CPU/RSS")


def check_meta(meta):
    ref = meta["stock"]
    require(ref["runner"] == sha(WORKER) and ref["program"] == sha(REPLAY), "worker sources")
    require(
        ref["lock"] == sha(WORKER.with_name("uv.lock")) and ref["notebook"] == NOTEBOOK, "inputs"
    )
    require(ref["versions"]["lenstronomy"] == "1.14.0", "lenstronomy")
    require(ref["versions"]["astropy"] == "7.2.4", "Astropy")
    require(ref["grids"]["count"] == 17939 and len(ref["grids"]["digest"]) == 64, "trace")
    require(ref["observed"]["failure"] is None and ref["observed"]["warnings"] == [], "stock")
    require(meta["order"] == ORDER and meta["diagnostic"] == DIAGNOSTIC, "protocol")
    require(meta["host"]["schedule"] == sha(HERE / "schedule.py"), "schedule")
    require(meta["measure"] == sha(HERE / "measure.py"), "driver")
    validate(ref, "stock", meta, True)
    validate(meta["grid"], "grid", meta, True)


def main(args):
    (binary,) = (args.install / "rastropy").glob("_native*.so")
    require(sha(args.notebook) == NOTEBOOK, "wrong notebook")
    for a in (args.reference, args.grid):
        require(a.with_suffix(".log").read_text().strip() == DIAGNOSTIC, "audit console")
    meta = dict(
        host=host(),
        order=ORDER,
        binary=sha(binary),
        measure=sha(Path(__file__)),
        stock=json.loads(args.reference.read_text()),
        grid=json.loads(args.grid.read_text()),
        diagnostic=DIAGNOSTIC,
    )
    check_meta(meta)
    out = args.output
    out.mkdir()
    (out / "plan.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    for i, order in enumerate(ORDER):
        for j, arm in enumerate(order):
            dest = out / f"{4 * i + j:02}-{arm}.json"
            paths = [str(ROOT)]
            if arm in ("density", "grid"):
                paths.append(str(args.install.resolve()))
            print(datetime.now(timezone.utc).isoformat(), dest.name, "started", flush=True)
            cmd = [sys.executable, "-B", str(WORKER), str(args.notebook), str(dest), arm]
            proc = subprocess.run(
                cmd,
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            dest.with_suffix(".log").write_bytes(proc.stdout)
            proc.check_returncode()
            require(proc.stdout.decode().strip() == DIAGNOSTIC, "unexpected console output")
            row = json.loads(dest.read_text())
            validate(row, arm, meta)
            print(dest.name, row["total_ns"] / 1e9, "s, verified", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("notebook", "install", "reference", "grid", "output"):
        parser.add_argument(name, type=Path)
    main(parser.parse_args())
