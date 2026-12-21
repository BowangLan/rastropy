"""One append-only journal per shard. Each visit runs in a new Python process."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.bls_objective import study
from docs.benchmarks.bls_screen.run import features
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.run import wheel
from docs.benchmarks.eclipse_grid.study import canonical, digest


def child(folder, index, case, arm, practice):
    label = study.timing.variant(arm)
    site = folder / label / "site" if label else folder / "absent"
    paths = [site, ROOT] if label else [ROOT]
    cmd = [
        sys.executable,
        "-BPs",
        str(study.HERE / "worker.py"),
        str(index),
        case,
        arm,
        str(site),
        "practice" if practice else "full",
    ]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
    value = subprocess.check_output(cmd, cwd=folder, env=env)
    record = json.loads(value)
    require(canonical(record) + b"\n" == value, "unambiguous output")
    return record


def run(folder, group, shard, practice=False):
    require("rastropy" not in sys.modules and __debug__, "parent isolation")
    plan = study.plan(group, shard, practice)
    variants = ("current", "preview") if group == "known" else ("current",)
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    name = f"{group}{shard:02d}" + ("-practice" if practice else "")
    path = raw / (name + ".jsonl")
    head = dict(
        group=group,
        shard=shard,
        practice=practice,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        host=host(),
        features=features(),
        previous=study.OLD,
        base=study.previous() if group == "known" else None,
        sources=study.sources(),
        binaries={label: wheel(folder / label) for label in variants},
        plan=plan,
    )
    study.check_host(head)
    print(name, canonical(head).decode(), flush=True)
    builds, pids, stack = {}, set(), None
    with path.open("xb") as journal:

        def save(event):
            journal.write(canonical(event) + b"\n")
            journal.flush()

        save(head)
        for index, case, order in plan:
            science = None
            for arm in order:
                print(index, case, arm, "starting", flush=True)
                label = study.timing.variant(arm)
                item = child(folder, index, case, arm, practice)
                visit = item["visit"]
                # Save all completed work before any comparison. Repeated
                # identical scientific payloads use their SHA-256 reference.
                event = dict(index=index, case=case, visit=visit)
                if science is None or canonical(science) != canonical(item["science"]):
                    event["science"] = item["science"]
                if item["stack"] != stack:
                    event["stack"] = item["stack"]
                if (label and label not in builds) or item["build"] != builds.get(label):
                    event["build"] = item["build"]
                if head["host"] != item["host"]:
                    event["host"] = item["host"]
                save(event)

                require(head["host"] == item["host"] == host(), "host change")
                require(visit["pid"] not in pids, "interpreter reuse")
                pids.add(visit["pid"])
                if stack is None:
                    stack = item["stack"]
                require(item["stack"] == stack and digest(canonical(stack)) == study.STACK, "stack")
                if label:
                    require(visit["native"] == head["binaries"][label]["native"], "binary")
                    require(builds.setdefault(label, item["build"]) == item["build"], "build")
                    study.check_build(item["build"])
                else:
                    require(visit["native"] is item["build"] is None, "reference isolation")
                if science is None:
                    science = item["science"]
                    study.check_science(science, *study.prepare(index, case, practice))
                require(canonical(science) == canonical(item["science"]), "scientific disagreement")
                study.check_visit(visit, arm, science)
                print(index, case, arm, visit["outcome"], "matched", flush=True)
            require(head["sources"] == study.sources(), "source drift")
            for label in variants:
                require(wheel(folder / label) == head["binaries"][label], "installation drift")
        save(dict(complete=True, visits=len(pids), prefix=sha(path)))
    print(name, sha(path), "complete", flush=True)
    return path


if __name__ == "__main__":
    directory, group, shard, mode = sys.argv[1:]
    require(mode in ("practice", "full"), "mode")
    run(Path(directory).resolve(), group, int(shard), mode == "practice")
