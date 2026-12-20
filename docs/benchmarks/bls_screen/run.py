"""Run only the declared paired comparisons, one process per visit."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.bls_screen import study
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.keller_sample import study as original
from docs.benchmarks.keller_sample.verify import read


def features():
    rows = Path("/proc/cpuinfo").read_text().splitlines()
    flags = [set(x.split(":", 1)[1].split()) for x in rows if x.startswith("flags")]
    require(flags and all({"avx2", "fma"} <= f for f in flags), "required CPU features")
    return ["avx2", "fma"]


def installations(folder):
    return {label: wheel(folder / label) for label in study.CANDIDATES}


def run(folder, index, smoke=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    mode = "smoke" if smoke else "full"
    key = "practice" if smoke else f"screen{index:02d}"
    target = raw / (key + ".json")
    require(not target.exists(), "existing result")
    name = study.TARGETS[index]
    machine = host()
    source = study.sources()
    binaries = installations(folder)
    doc = dict(
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        shard=index % study.SHARDS,
        host=machine,
        preview=study.PREVIEW,
        features=features(),
        sources=source,
        binaries=binaries,
        builds={},
        index=index,
        order=study.PLAN[index],
        visits=[],
        complete=False,
    )
    expected = None if smoke else canonical(read(index)["science"])
    print("Target", index, name, canonical(doc).decode(), flush=True)
    with (raw / (key + ".jsonl")).open("xb") as journal:
        journal.write(canonical(doc) + b"\n")
        journal.flush()
        for arm in doc["order"]:
            label = study.variant(arm)
            site = folder / label / "site" if label else folder / "absent"
            paths = [site, ROOT] if label else [ROOT]
            cmd = [
                sys.executable,
                "-BPs",
                str(original.HERE / "worker.py"),
                name,
                study.worker_arm(arm),
                str(site),
                mode,
            ]
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
            value = subprocess.check_output(cmd, cwd=folder, env=env)
            r = json.loads(value)
            journal.write(canonical(dict(arm=arm, worker=r)) + b"\n")
            journal.flush()
            require(canonical(r) + b"\n" == value and r["host"] == machine, "worker")
            require(r["visit"]["arm"] == study.worker_arm(arm), "process order")
            require(doc.setdefault("stack", r["stack"]) == r["stack"], "reference modules")
            if label:
                require(r["native"] == binaries[label]["native"], "binary")
                require(doc["builds"].setdefault(label, r["build"]) == r["build"], "profile")
            else:
                require(r["native"] is r["build"] is None, "stock")
            actual = canonical(r["science"])
            if expected is None:
                expected = actual
            require(expected == actual, "scientific disagreement")
            doc.setdefault("science", r["science"])
            original.verify_science(r["science"], index, smoke)
            visit = dict(r["visit"], arm=arm, native=r["native"])
            original.verify_visit(visit, arm, digest(expected))
            doc["visits"].append(visit)
            require(machine == host() and source == study.sources(), "source drift")
            require(binaries == installations(folder), "binary drift")
            print(index, arm, "matched both grids", flush=True)
    doc["complete"] = True
    study.verify(doc, index, smoke)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(key, "complete", sha(target), flush=True)


if __name__ == "__main__":
    out, task = Path(sys.argv[1]).resolve(), sys.argv[2]
    if task == "smoke":
        run(out, 0, True)
    else:
        require(task in map(str, range(study.SHARDS)), "shard")
        for i in range(int(task), len(study.TARGETS), study.SHARDS):
            run(out, i)
