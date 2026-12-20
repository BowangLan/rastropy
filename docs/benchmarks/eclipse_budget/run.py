"""Keep every visit in order, including the journal if a subsequent check fails."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_budget import study
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical


def execute(folder, arm):
    paths = [ROOT]
    if arm.startswith("rust"):
        paths.insert(0, folder / "site")
    return subprocess.check_output(
        [sys.executable, "-BPs", str(study.HERE / "worker.py"), str(folder), arm],
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths))),
        cwd=folder,
        timeout=10000,
    )


def run(folder, batch, smoke):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir()
    (folder / "csv").mkdir()
    key = "practice" if smoke else f"budget{batch:02d}"
    curves = study.targets(batch, smoke)
    reference = study.known(batch, smoke, curves)
    source = folder / "batch.csv"
    source.write_bytes(study.data(curves))
    doc = dict(
        complete=False,
        batch=batch,
        smoke=smoke,
        host=host(),
        sources=study.sources(),
        binaries=wheel(folder),
        order=study.PLAN[batch],
        input=sha(source),
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        visits=[],
        outcomes={},
    )
    print("Starting", key, doc["host"]["revision"], doc["host"]["model"], flush=True)
    with (raw / f"{key}.jsonl").open("xb") as log:
        log.write(canonical(doc) + b"\n")
        for arm in doc["order"]:
            print("Running", arm, flush=True)
            result = execute(folder, arm)
            log.write(result)
            log.flush()
            payload = json.loads(result)
            require(canonical(payload) + b"\n" == result, "encoding")
            require(
                payload["host"] == doc["host"] and payload["input"] == doc["input"], "conditions"
            )
            require(doc.setdefault("stack", payload["stack"]) == payload["stack"], "reference")
            if arm.startswith("rust"):
                require(payload["native"] == doc["binaries"]["native"], "binary")
                require(doc.setdefault("build", payload["build"]) == payload["build"], "build")
            else:
                require(payload["native"] is payload["build"] is None, "stock")
            policy = arm.split("_")[1]
            out = payload["outcome"]
            study.check_outcome(out, reference, policy == "screen")
            expected = doc["outcomes"].setdefault(policy, out)
            require(canonical(expected) == canonical(out), "changed output")
            visit = payload["visit"]
            study.verify_visit(visit, arm, expected)
            doc["visits"].append(visit)
            print(arm, "checked", visit["digest"], flush=True)
    require(study.sources() == doc["sources"] and host() == doc["host"], "source or host change")
    require(wheel(folder) == doc["binaries"] and sha(source) == doc["input"], "input change")
    doc["complete"] = True
    study.verify(doc, batch, smoke)
    dest = raw / f"{key}.json"
    dest.write_bytes(canonical(doc) + b"\n")
    print(key, "complete", sha(dest), flush=True)


if __name__ == "__main__":
    mode = sys.argv[2]
    run(Path(sys.argv[1]).resolve(), 0 if mode == "smoke" else int(mode), mode == "smoke")
