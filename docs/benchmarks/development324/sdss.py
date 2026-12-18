"""Recheck the Galactic latitude selection with the real SDSS DR7 names."""

import gc
import gzip
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from itertools import islice
from pathlib import Path

from benchmarks.coordinate_text import fixed_digits
from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "development210/inputs/sdss-dr7qso.dat.gz"
ARMS = ("stock", "control", "current", "fixed")
EVENT = "coordinates.SkyCoord.__init__|rust|ICRS sexagesimal pairs"
FILES = [
    HERE / "sdss.py",
    HERE / "SDSS.md",
    ROOT / ".github/workflows/sdss-names.yml",
    ROOT / "benchmarks/coordinate_text.py",
    ROOT / "src/rastropy/_coordinate_text.py",
    ROOT / "rust/src/angle_parse.rs",
    ROOT / "uv.lock",
    ROOT / "Cargo.lock",
]


def names():
    with gzip.open(SOURCE, "rt", encoding="ascii") as f:
        rows = ["J" + s[:18] for s in islice(f, 80, None)]
    require(len(rows) == SDSS_ROWS and all(len(s) == 19 for s in rows), "name format")
    return rows


def visit(arm, warm):
    import astropy
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import Angle, SkyCoord

    rt = binary = None
    if arm == "current":
        import rastropy as rt
        from rastropy import _native

        binary = sha(Path(_native.__file__))

    data = names()

    def source():
        return hashlib.sha256("".join(data).encode("ascii")).hexdigest()

    initial = source()
    bindings = SkyCoord.__init__, Angle.__new__

    def evaluate(labels):
        args = fixed_digits(labels) if arm == "fixed" else (labels,)
        pos = SkyCoord(*args, unit=(u.hourangle, u.deg))
        gal = pos.galactic
        return pos, gal, np.abs(gal.b) >= 45 * u.deg

    with rt.accelerate_angle_parsing() if rt else nullcontext():
        evaluate(["J023501.11-122233.0"] * 256)
    gc.collect()
    trace = rt.capture_dispatch() if warm and rt else nullcontext()
    with warnings.catch_warnings(record=True) as log, trace as calls:
        warnings.simplefilter("always")
        start = time.perf_counter_ns(), time.process_time_ns()
        with rt.accelerate_angle_parsing() if rt else nullcontext() as scope:
            pos, gal, high = evaluate(data)
        end = time.perf_counter_ns(), time.process_time_ns()
    require(type(pos) is type(gal) is SkyCoord and not log, "class or warning")
    require(initial == source() and bindings == (SkyCoord.__init__, Angle.__new__), "state")
    if rt:
        require(
            scope.restored
            and scope.counts["coordinate_batches"] == 1
            and scope.counts["coordinate_rows"] == SDSS_ROWS,
            "dispatch",
        )
    else:
        require("rastropy" not in sys.modules, "import isolation")
    require(high.dtype == bool and high.sum() == 73277, "selection")

    def stamp(a):
        require(a.shape == (SDSS_ROWS,) and np.isfinite(a).all(), "output")
        return [
            type(a).__name__,
            str(getattr(a, "unit", "")),
            a.dtype.str,
            hashlib.sha256(np.asarray(a).tobytes()).hexdigest(),
        ]

    return dict(
        arm=arm,
        source=initial,
        binary=binary,
        calls={"|".join(k): v for k, v in (calls or {}).items()},
        versions=[astropy.__version__, np.__version__],
        clocks=[b - a for a, b in zip(start, end, strict=True)],
        selected=int(high.sum()),
        observed=[stamp(x) for x in (pos.ra, pos.dec, gal.l, gal.b, high)],
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def validate(row, arm, stock, binary, warm):
    require(row["arm"] == arm and row["binary"] == (binary if arm == "current" else None), "arm")
    require(row["calls"] == ({EVENT: 1} if arm == "current" and warm else {}), "trace")
    require(row["versions"] == ["7.2.4", "2.5.5"] and row["source"] == stock["source"], "input")
    require(row["observed"] == stock["observed"] and row["selected"] == 73277, "data")
    require(
        len(row["clocks"]) == 2
        and all(type(c) is int and c > 0 for c in row["clocks"])
        and row["peak"] > 0,
        "timing",
    )


def run(output):
    require(sha(SOURCE) == SDSS_SHA, "source")
    (path,) = (ROOT / "src/rastropy").glob("_native*.so")

    def files():
        return {str(p.relative_to(ROOT)): sha(p) for p in FILES}

    doc = dict(
        host=host(),
        run=os.getenv("GITHUB_RUN_ID"),
        input=SDSS_SHA,
        sources=files(),
        binary=sha(path),
        records=[],
    )
    stock = None
    for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
        arms = {}
        for arm in order:
            cmd = [sys.executable, "-sB", __file__, arm, "warm" if not i else "timed"]
            row = json.loads(subprocess.check_output(cmd))
            if stock is None:
                stock = row
            validate(row, arm, stock, doc["binary"], i == 0)
            arms[arm] = row
        doc["records"].append(dict(order=order, arms=arms))
        output.write_text(json.dumps(doc, allow_nan=False, separators=(",", ":")) + "\n")
        print(i, order, stock["selected"], flush=True)
    require(
        sha(SOURCE) == SDSS_SHA and files() == doc["sources"] and sha(path) == doc["binary"],
        "unchanged",
    )


if __name__ == "__main__":
    if len(sys.argv) == 3:
        print(json.dumps(visit(sys.argv[1], sys.argv[2] == "warm")))
    else:
        run(Path(sys.argv[1]))
