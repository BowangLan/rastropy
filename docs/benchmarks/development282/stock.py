"""Untimed Astropy-only control for machine differences in two schedule snapshots."""

import json
import os
import subprocess
import sys
from pathlib import Path

import slots
from measure import ENV, HERE, ROOT, VERSIONS, observing, previous, require, sha

FEATURES = ("X86_V3", "X86_V4", "AVX512_ICL", "AVX512_SPR")
LEVELS = (4, 3, 2, 2, 3, 4)


def cpu():
    from numpy._core import _multiarray_umath as lib

    require(lib.__cpu_baseline__ == ["X86_V2"], "unexpected NumPy baseline")
    require(tuple(lib.__cpu_dispatch__) == FEATURES, "unexpected NumPy dispatch")
    return [key for key in FEATURES if lib.__cpu_features__[key]]


def sources():
    return {
        **slots.sources(),
        **{str(p.relative_to(ROOT)): sha(p) for p in (HERE / "stock.py", HERE / "stock.sh")},
    }


def disable(level, found):
    return [f for f in found if f in FEATURES[level - 2 :]] if level < 4 else []


def check_stock(w):
    require((w["case"], w["number"], w["round"], w["arm"]) == ("adapted", 0, 0, "stock"), "stock")
    require(w["adapter"] is w["native"] is None and not w["calls"], "Rastropy imported")
    require(
        w["versions"] == VERSIONS and w["source"] == slots.guide.SOURCE[0], "version or tutorial"
    )
    require(w["replay"] == observing.code() and w["code"] == previous.scripts(), "replay")
    host = w["host"]
    require(
        host["environment"] == ENV and len(host["cpus"]) == 1 and host["python"] == "3.12.16",
        "host",
    )
    slots.inspect_slots(w)
    return previous.digest(observing.check_schedule(w["output"], True, {}))


def validate(data):
    require(data["code"] == sources(), "source")
    rows = data["records"]
    require(len(rows) == len(LEVELS), "process count")
    host = rows[0]["host"]
    found = rows[0]["enabled"]
    require(
        found == [key for key in FEATURES if key in found] and "X86_V3" in found, "dispatch list"
    )
    signatures = {}
    result = []
    for level, w in zip(LEVELS, rows, strict=True):
        off = disable(level, found)
        require(w["host"] == host and w["disabled"] == off, "host or environment")
        require(w["enabled"] == [key for key in found if key not in off], "dispatch")
        key = tuple(w["enabled"])
        sig = check_stock(w)
        require(sig in slots.signatures(), "unseen stock observation")
        require(signatures.setdefault(key, sig) == sig, "unstable stock observation")
        result.append(sig)
    return result


def drive(folder):
    raw = folder / "raw"
    raw.mkdir()
    rows = []
    found = cpu()
    for i, level in enumerate(LEVELS):
        env = dict(os.environ)
        off = disable(level, found)
        if off:
            env["NPY_DISABLE_CPU_FEATURES"] = ",".join(off)
        path = raw / f"{i}.json"
        subprocess.run(
            [sys.executable, "-sB", __file__, str(folder), str(path)], env=env, check=True
        )
        row = previous.read(path)
        rows.append(row)
        print(i, row["enabled"], check_stock(row), flush=True)
    data = dict(code=sources(), records=rows)
    (folder / "measurements.json").write_text(
        json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    )
    validate(data)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if len(sys.argv) == 3:
        row = slots.worker(folder, 0)
        row.update(
            enabled=cpu(),
            disabled=list(filter(None, os.getenv("NPY_DISABLE_CPU_FEATURES", "").split(","))),
        )
        Path(sys.argv[2]).write_text(json.dumps(row, allow_nan=False))
    else:
        require("NPY_DISABLE_CPU_FEATURES" not in os.environ, "already restricted")
        drive(folder)
