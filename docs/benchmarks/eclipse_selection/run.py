"""Run all pairs for one shard. Every worker starts fresh with one allowed logical CPU."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection.sample import HERE
from docs.benchmarks.eclipse_selection.study import (
    SHARDS,
    check_science,
    check_visit,
    identity,
    inputs,
    rows,
    schedule,
    verify,
)


def execute(folder, index, case, arm, smoke):
    mode = "smoke" if smoke else "full"
    site = folder / "site"
    paths = [ROOT] if arm == "stock" else [site, ROOT]
    return subprocess.check_output(
        [
            sys.executable,
            "-BPs",
            str(HERE / "worker.py"),
            str(index),
            case,
            arm,
            str(site),
            mode,
        ],
        cwd=folder,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths))),
        timeout=3000,
    )


def run(folder, shard, smoke=False):
    require(__debug__ and "rastropy" not in sys.modules, "independent parent")
    raw = folder / "records"
    raw.mkdir()
    key = "practice" if smoke else f"cohort{shard:02d}"
    dest = raw / f"{key}.json"
    initial = identity(smoke)
    machine, binaries = host(), wheel(folder)
    doc = dict(
        shard=shard,
        artificial=smoke,
        sources=initial,
        host=machine,
        binaries=binaries,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        pairs=[],
        complete=False,
    )
    with (raw / f"{key}.jsonl").open("xb") as log:
        log.write(canonical(doc) + b"\n")
        print("Starting", key, machine["model"], machine["revision"], flush=True)
        for index, case, order in schedule(shard):
            block = dict(visits=[])
            series, meta = inputs(index, case, *rows(index, smoke), smoke)
            for arm in order:
                raw_visit = execute(folder, index, case, arm, smoke)
                log.write(raw_visit)
                log.flush()
                result = json.loads(raw_visit)
                require(canonical(result) + b"\n" == raw_visit, "encoding")
                require(result["host"] == machine, "host")
                require(doc.setdefault("stack", result["stack"]) == result["stack"], "stack")
                if arm == "stock":
                    require(result["native"] is result["build"] is None, "reference")
                else:
                    require(result["native"] == binaries["native"], "native binary")
                    require(doc.setdefault("build", result["build"]) == result["build"], "build")
                science = block.setdefault("science", result["science"])
                require(canonical(science) == canonical(result["science"]), "result disagreement")
                check_science(science, series, meta)
                visit = result["visit"]
                check_visit(visit, arm, science)
                block["visits"].append(visit)
                require(host() == machine and identity(smoke) == initial, "environment changed")
                require(wheel(folder) == binaries, "installation changed")
            doc["pairs"].append(block)
            print(index, case, "matched", digest(canonical(block)), flush=True)
    doc["complete"] = True
    verify(doc, shard, smoke=smoke)
    with dest.open("xb") as stream:
        stream.write(canonical(doc) + b"\n")
    print(key, "complete", sha(dest), flush=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    task = sys.argv[2]
    require(task == "smoke" or task in map(str, range(SHARDS)), "shard")
    run(folder, 0 if task == "smoke" else int(task), smoke=task == "smoke")
