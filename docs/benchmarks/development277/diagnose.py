"""Report cross-host scheduling differences without admitting any timings."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from run import (
    ARMS,
    HERE,
    OLD,
    PREVIOUS,
    ROOT,
    SCHEDULES,
    digest,
    host,
    observing,
    read,
    require,
    scripts,
    sha,
    source,
)


def reference(case):
    group = read(OLD / "measurements.json")["cases"][case]
    images = [group["figures"][k] for k in group["samples"][0]["plots"]]
    return dict(group["output"], figures=images)


def changes(x, y):
    return sorted(k for k in x.keys() | y.keys() if x.get(k) != y.get(k))


def compare(case, rows):
    adapted = case == "adapted"
    earlier = observing.check_schedule(reference(case), adapted, {})
    pixels = {}
    outputs = []
    binary = rows[-1]["native"]
    require(observing.valid_hash(binary), "native digest")
    for i, (row, arm) in enumerate(zip(rows, ARMS, strict=True)):
        require((row["case"], row["number"], row["arm"], row["round"]) == (case, i, arm, 0), arm)
        require(row["host"] == rows[0]["host"] and len(row["host"]["cpus"]) == 1, "host")
        require(row["code"] == scripts() and row["replay"] == observing.code(), "replay")
        require(row["versions"] == ["7.2.4", "2.5.5", "2.0.1.5", "0.10.1", "3.10.9"], "versions")
        require(row["source"] == source(case, HERE)[1], "tutorial")
        if arm in ("current", "previous"):
            expected = PREVIOUS if arm == "previous" else sha(ROOT / "src/rastropy/time/_scales.py")
            require(row["adapter"] == expected and row["native"] == binary, "build")
            hits = [r for r in row["calls"] if r[:2] == ["time.utc_offset", "rust"]]
            require(bool(hits) == (arm == "current"), "dispatch")
        else:
            require(row["adapter"] is row["native"] is None and not row["calls"], "stock")
        outputs.append(observing.check_schedule(row["output"], adapted, pixels))
    return dict(
        prior_reference=digest(earlier),
        changed_reference_fields=changes(earlier, outputs[0]),
        changed_stock_fields={arm: changes(outputs[0], v) for arm, v in zip(ARMS, outputs)},
        signatures=[digest(r) for r in outputs],
    )


def run(args):
    out = args.output
    out.mkdir(exist_ok=False)
    for case in SCHEDULES:
        rows = []
        for i, arm in enumerate(ARMS):
            path = str(ROOT)
            if arm in ("previous", "current"):
                path = str(getattr(args, arm).resolve()) + os.pathsep + path
            cmd = [sys.executable, "-B", HERE / "run.py", args.inputs, case, "--worker", str(i)]
            proc = subprocess.run(cmd, env=dict(os.environ, PYTHONPATH=path), capture_output=True)
            if proc.returncode or proc.stderr:
                sys.stderr.buffer.write(proc.stderr)
                raise RuntimeError(f"failed {case} {arm}")
            row = json.loads(proc.stdout)
            require(row["host"] == host(), "runner")
            if arm in ("previous", "current"):
                (binary,) = (getattr(args, arm) / "rastropy").glob("_native*.so")
                require(row["native"] == sha(binary), "extension")
            rows.append(row)
        result = compare(case, rows)
        print("Schedule diagnostics", case, json.dumps(result, sort_keys=True), flush=True)
        file = out / f"{case}.json"
        file.write_text(json.dumps(dict(result=result, rows=rows), indent=2) + "\n")
        require(not any(result["changed_stock_fields"].values()), "within-run differences")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "current", "previous", "output"):
        p.add_argument(key, type=Path)
    run(p.parse_args())
