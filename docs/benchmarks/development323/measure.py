"""Prepare a ZTF ASCII target list and run four balanced arms in fresh interpreters."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from worker import ARMS, EVENT, HERE, INPUT, TIERS

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha

TEXT = {
    "medium": "52af8203a403861d41bb720f5a08f68277a0441a492bfe1a5c291a43af0536b0",
    "large": "c2ad635edda2eec576bde0a89ce2580a1db8c4ac6a2c5a7bae0526447fa67c41",
    "super": "c20ffc10257141a83af5d0683e971b331a585387a4aad1a14fa58a5231250b8c",
    "full": "07032ed2668aa9bf70df443efe3ecbdaf8086e6d63829a7a0adb153064a31580",
}
FILES = (
    "rust/src/angle_parse.rs",
    "rust/src/lib.rs",
    "src/rastropy/_coordinate_text.py",
    "src/rastropy/_angle_scope.py",
    "src/rastropy/coordinates/__init__.py",
    "Cargo.lock",
    "uv.lock",
    ".github/workflows/ztf-positions.yml",
)


def sources():
    paths = [ROOT / k for k in FILES] + [HERE / k for k in ("worker.py", "measure.py", "METHOD.md")]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def prepare(path, tier, out):
    import numpy as np
    import pyarrow.parquet as pq

    require(sha(path) == INPUT, "ZTF Parquet SHA-256")
    table = pq.ParquetFile(path).read(columns=["objra", "objdec"], use_threads=False)
    require(table.num_rows == 899259, "shard")
    n = table.num_rows if tier == "full" else TIERS[tier][0]
    values = np.column_stack(
        [table[name].to_numpy()[:n].astype(np.float64) for name in table.column_names]
    )
    np.savetxt(out, values, fmt="%.8f")
    require(sha(out) == TEXT[tier], "target list")


def validate(row, stock, arm, native, warm):
    rust = arm == "current"
    require(row["arm"] == arm and row["binary"] == (native if rust else None), "arm isolation")
    require(row["calls"] == ({EVENT: 1} if rust and warm else {}), "trace")
    require(row["versions"] == dict(astropy="7.2.4", numpy="2.5.5"), "versions")
    require(row["observed"] == stock["observed"], "angle bytes or product")
    require(set(row["ns"]) == {"constructor", "total"}, "timer")
    inner, total = (row["ns"][k] for k in ("constructor", "total"))
    require(
        len(inner) == len(total) == 2
        and all(type(a) is type(b) is int and 0 < a < b for a, b in zip(inner, total, strict=True)),
        "clock bounds",
    )
    require(row["peak_kib"] > 0, "peak")


def run(path, tier, output):
    n, blocks = TIERS[tier]
    (binary,) = (ROOT / "src/rastropy").glob("_native*.so")
    doc = dict(
        host=host(),
        run=os.getenv("GITHUB_RUN_ID"),
        native=sha(binary),
        tier=tier,
        input=INPUT,
        text=TEXT[tier],
        sources=sources(),
        records=[],
    )
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        lines = work / "positions.txt"
        prepare(path, tier, lines)
        stock = None
        for i, order in enumerate([list(ARMS), *orders(ARMS, blocks)]):
            rows = {}
            for arm in order:
                dest = work / "galactic.txt"
                command = [
                    sys.executable,
                    "-sB",
                    str(HERE / "worker.py"),
                    str(lines),
                    tier,
                    arm,
                    str(dest),
                    "warm" if not i else "timed",
                ]
                row = json.loads(subprocess.check_output(command, cwd=work))
                if stock is None:
                    stock = row
                validate(row, stock, arm, doc["native"], i == 0)
                require(
                    sha(dest) == row["observed"]["file"] and sha(lines) == TEXT[tier], "file digest"
                )
                dest.unlink()
                rows[arm] = row
            doc["records"].append(dict(order=order, arms=rows))
            output.write_text(json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
            print(tier, i, order, n, "positions", flush=True)
    require(
        sha(path) == INPUT and sha(binary) == doc["native"] and sources() == doc["sources"],
        "unchanged",
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]))
