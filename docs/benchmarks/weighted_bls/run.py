"""Record one complete machine shard in visit order. Never resume a partial journal."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.bls_screen.run import features
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.weighted_bls import study


def child(folder, index, objective, arm, practice):
    label = study.timing.variant(arm)
    site = folder / label / "site" if label else folder / "absent"
    paths = [site, ROOT] if label else [ROOT]
    cmd = [
        sys.executable,
        "-BPs",
        str(study.HERE / "worker.py"),
        str(index),
        objective,
        arm,
        str(site),
        "practice" if practice else "full",
    ]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
    value = subprocess.check_output(cmd, cwd=folder, env=env)
    item = json.loads(value)
    require(canonical(item) + b"\n" == value, "unambiguous output")
    return item


def run(folder, objective, shard, practice=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    name = f"{objective}{shard:02d}" + ("-practice" if practice else "")
    path = raw / (name + ".jsonl")
    head = dict(
        objective=objective,
        shard=shard,
        practice=practice,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        host=host(),
        features=features(),
        previous=study.OLD,
        sources=study.sources(),
        binaries={label: wheel(folder / label) for label in study.timing.CANDIDATES},
        plan=study.plan(objective, shard, practice),
    )
    study.check_host(head)
    print(name, canonical(head).decode(), flush=True)
    pids, builds = set(), {}
    with path.open("xb") as journal:

        def save(event):
            journal.write(canonical(event) + b"\n")
            journal.flush()

        save(head)
        for i, order in head["plan"]:
            science = None
            for arm in order:
                print(i, objective, arm, "starting", flush=True)
                item = child(folder, i, objective, arm, practice)
                visit = item["visit"]
                # Preserve every differing output before the agreement check.
                # Repeated scientific payloads are identified by their SHA-256.
                result = item.pop("science")
                if science is None or canonical(result) != canonical(science):
                    item["science"] = result
                save(dict(index=i, **item))
                require(head["host"] == item["host"] == host(), "host")
                require(visit["pid"] not in pids, "interpreter reuse")
                pids.add(visit["pid"])
                require(digest(canonical(item["stack"])) == study.base.STACK, "stack")
                label = study.timing.variant(arm)
                if label:
                    require(visit["native"] == head["binaries"][label]["native"], "binary")
                    require(builds.setdefault(label, item["build"]) == item["build"], "build")
                    study.base.check_build(item["build"])
                else:
                    require(visit["native"] is item["build"] is None, "reference isolation")
                if science is None:
                    science = result
                    study.check_science(science, *study.prepare(i, practice), objective)
                require(canonical(science) == canonical(result), "scientific disagreement")
                study.base.check_visit(visit, arm, science)
                print(i, objective, arm, visit["outcome"], "matched", flush=True)
            for label, value in head["binaries"].items():
                require(wheel(folder / label) == value, "installation drift")
        require(head["sources"] == study.sources(), "source drift")
        save(dict(complete=True, visits=len(pids), prefix=sha(path)))
    print(name, sha(path), "complete", flush=True)
    return path


if __name__ == "__main__":
    directory, objective, shard, mode = sys.argv[1:]
    require(mode in ("practice", "full"), "mode")
    run(Path(directory).resolve(), objective, int(shard), mode == "practice")
