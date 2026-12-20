"""Run four independent visits for each source and retain completed targets."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import REFERENCE, canonical, digest
from docs.benchmarks.keller_sample.archive import HERE
from docs.benchmarks.keller_sample.study import (
    PLAN,
    SHARDS,
    TARGETS,
    sources,
    verify,
    verify_science,
    verify_visit,
)


def run(folder, index, smoke=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    mode = "smoke" if smoke else "full"
    key = f"target{index:02d}" if not smoke else "practice"
    target = raw / (key + ".json")
    require(not target.exists(), "existing result")
    name = TARGETS[index]
    source = sources()
    machine = host()
    binaries = wheel(folder)
    doc = dict(
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        shard=index % SHARDS,
        host=machine,
        sources=source,
        binaries=binaries,
        index=index,
        order=PLAN[index],
        visits=[],
        complete=False,
    )
    print("Target", index, name, canonical(doc).decode(), flush=True)
    with (raw / (key + ".jsonl")).open("xb") as journal:
        journal.write(canonical(doc) + b"\n")
        for arm in doc["order"]:
            paths = [ROOT] if arm in REFERENCE else [folder / "site", ROOT]
            cmd = [
                sys.executable,
                "-BPs",
                str(HERE / "worker.py"),
                name,
                arm,
                str(folder / "site"),
                mode,
            ]
            result = subprocess.check_output(
                cmd, cwd=folder, env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
            )
            journal.write(result)
            journal.flush()
            r = json.loads(result)
            require(canonical(r) + b"\n" == result and r["host"] == machine, "worker")
            require(doc.setdefault("stack", r["stack"]) == r["stack"], "reference modules")
            if arm in REFERENCE:
                require(r["native"] is r["build"] is None, "stock")
            else:
                require(r["native"] == binaries["native"], "binary")
                require(doc.setdefault("build", r["build"]) == r["build"], "build")
            require(
                doc.setdefault("science", r["science"]) == r["science"], "scientific disagreement"
            )
            verify_science(r["science"], index, smoke)
            visit = r["visit"]
            verify_visit(visit, arm, digest(canonical(doc["science"])))
            doc["visits"].append(visit)
            require(
                host() == machine and sources() == source and wheel(folder) == binaries, "drift"
            )
            print(index, arm, "matched both grids", flush=True)
    doc["complete"] = True
    verify(doc, index, smoke)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(key, "complete", sha(target), flush=True)


if __name__ == "__main__":
    out, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    if task == "smoke":
        run(out, 0, True)
    else:
        require(task in map(str, range(SHARDS)), "shard")
        for i in range(int(task), len(TARGETS), SHARDS):
            run(out, i)
