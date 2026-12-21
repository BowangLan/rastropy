"""Run the frozen local BLS comparison, recording every completed visit in order."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.bls_resolution.run import installed
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.eclipse_update import study


def execute(folder, arm, mode):
    paths = [ROOT]
    if arm in study.RUST:
        paths.insert(0, folder / "site")
    data = subprocess.check_output(
        [
            sys.executable,
            "-BPs",
            "-m",
            "docs.benchmarks.eclipse_update.worker",
            str(folder),
            arm,
            mode,
        ],
        cwd=folder,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths))),
    )
    response = json.loads(data)
    require(canonical(response) + b"\n" == data, "worker output")
    return response


def measure(folder, mode):
    require(mode in ("practice", "full") and "rastropy" not in sys.modules and __debug__, "driver")
    practice = mode == "practice"
    name = "practice" if practice else "updated"
    order = study.schedule()[:1] if practice else study.schedule()
    runs = folder / "records"
    runs.mkdir(exist_ok=False)
    doc = dict(
        order=order,
        host=host(),
        inputs=[sha(p) for p in study.INPUT],
        sources=study.sources(),
        practice=practice,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        wheel=installed(folder),
        complete=False,
        visits=[],
    )
    with (runs / f"{name}.jsonl").open("xb") as f:
        f.write(canonical(doc) + b"\n")
        for i, arms in enumerate(order):
            for pos, arm in enumerate(arms):
                f.flush()
                print("starting", i, pos, arm, flush=True)
                obj = execute(folder, arm, mode)
                f.write(canonical(obj) + b"\n")
                f.flush()
                require(host() == doc["host"] == obj["host"], "host")
                require(
                    study.sources() == doc["sources"] and installed(folder) == doc["wheel"],
                    "installation",
                )
                for key in ("stack", "outcome"):
                    require(
                        canonical(obj[key]) == canonical(doc.setdefault(key, obj[key])),
                        f"{key} mismatch",
                    )
                if arm in study.RUST:
                    require(obj["build"] == doc.setdefault("build", obj["build"]), "build")
                else:
                    require(obj["build"] is None, "stock build")
                v = obj["visit"]
                study.check_visit(v, arm, doc["outcome"])
                doc["visits"].append(dict(**v, round=i, position=pos))
                if i == 0 and pos == 0:
                    study.check_result(obj["outcome"], practice)
                print("verified", i, pos, arm, v["digest"], flush=True)
    doc["complete"] = True
    study.verify(doc, practice)
    dest = runs / f"{name}.json"
    with dest.open("xb") as file:
        file.write(canonical(doc) + b"\n")
    print(dest.name, sha(dest), flush=True)


if __name__ == "__main__":
    measure(Path(sys.argv[1]).resolve(), sys.argv[2])
