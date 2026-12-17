"""Alternate fresh interpreters and require exact replay before scoring a round."""

import json
import os
import subprocess
import sys
from pathlib import Path

from protocol import BEFORE, CASES, HERE, ROOT, check, manifest, require, schedule, sha

from docs.benchmarks.development275.schedule import host
from docs.benchmarks.development280.design import canonical


def measure(task, out):
    config = host()
    require(config["python"] == "3.12.16" and __debug__, "runtime")
    path = out / CASES[task][1]
    require(sha(path) == CASES[task][2], "data")
    group = [int(i) for i in os.environ["LENS_CPUS"].split(",")]
    require(2 <= len(group) <= 4 and group[0] == config["cpus"][0], "need at least two CPUs")
    raw = out / "raw"
    raw.mkdir()
    (wheel,) = (out / "wheels").glob("*.whl")
    (native,) = (out / "site/rastropy").glob("_native*.so")
    (old_wheel,) = (out / "before-wheels").glob("*.whl")
    (old_native,) = (out / "before-site/rastropy").glob("_native*.so")
    require(sha(old_native) != sha(native), "need two separate releases")
    record = dict(
        before_revision=BEFORE,
        before_wheel=sha(old_wheel),
        before_binary=sha(old_native),
        task=task,
        host=config,
        group=group,
        sources=manifest(),
        wheel=sha(wheel),
        binary=sha(native),
        rounds=[],
    )
    for idx, order in enumerate(schedule()):
        entries = {}
        for arm in order:
            dest = raw / f"{idx}-{arm}.json"
            cpus = group if arm == "parallel" else config["cpus"]
            args = [
                "taskset",
                "-c",
                ",".join(map(str, cpus)),
                sys.executable,
                "-Bs",
                str(HERE / "visit.py"),
                task,
                arm,
                str(path),
                str(dest),
                "gate" if idx == 0 else "time",
            ]
            imports = [str(ROOT)]
            if arm in ("serial", "parallel", "previous"):
                imports.insert(0, str(out / ("before-site" if arm == "previous" else "site")))
            subprocess.run(
                args,
                check=True,
                cwd=ROOT,
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(imports)),
            )
            row = json.loads(dest.read_bytes())
            entries[arm] = row
            if idx == 0 and arm == "stock":
                first = row
            if idx == 0 and arm == "serial":
                record["lanes"] = row["density_lanes"]
                print("density lanes", record["lanes"], flush=True)
            print(task, idx, arm, row["wall"] / 1e9, row["calls"], flush=True)
            check(task, arm, row, first, idx == 0, record)
        record["rounds"].append(dict(order=order, entries=entries))
    require(record["sources"] == manifest() and sha(path) == CASES[task][2], "sources changed")
    with (out / "measurements.json").open("xb") as f:
        f.write(canonical(record))


if __name__ == "__main__":
    measure(sys.argv[1], Path(sys.argv[2]).resolve())
