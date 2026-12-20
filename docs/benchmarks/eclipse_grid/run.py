"""Run visits one at a time. Stop on the first discrepancy, keeping the partial record."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.study import (
    HERE,
    REFERENCE,
    canonical,
    plan,
    sources,
    verify,
    verify_visit,
)


def wheel(out):
    (archive,) = (out / "wheels").glob("*.whl")
    (lib,) = (out / "site" / "rastropy").glob("_native*.so")
    return dict(wheel=sha(archive), native=sha(lib))


def run(folder, case):
    require("rastropy" not in sys.modules and __debug__, "parent")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    completed = raw / f"{case}.json"
    journal = raw / f"{case}-visits.jsonl"
    require(not completed.exists() and not journal.exists(), "fresh directory")
    info = host()
    pins = sources()
    binaries = wheel(folder)
    meta = dict(
        case=case,
        host=info,
        sources=pins,
        binaries=binaries,
        job=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
    )
    doc = dict(**meta, rounds=[], complete=False)
    print("Machine", canonical(info).decode(), flush=True)
    with journal.open("xb") as log:
        log.write(canonical(meta) + b"\n")
        for i, row in enumerate(plan(case)):
            visits = []
            for arm in row:
                site = folder / "site"
                paths = [ROOT] if arm in REFERENCE else [site, ROOT]
                env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
                raw_visit = subprocess.check_output(
                    [sys.executable, "-BPs", str(HERE / "worker.py"), case, arm, str(i), str(site)],
                    cwd=folder,
                    env=env,
                    timeout=2700,
                )
                log.write(raw_visit)
                log.flush()
                current = json.loads(raw_visit)
                require(current["host"] == info, "machine drift")
                for key in ("stack", "science"):
                    require(current[key] == doc.setdefault(key, current[key]), "drift in " + key)
                if arm in REFERENCE:
                    require(current["site"] is current["build"] is None, "stock isolation")
                else:
                    require(current["site"] == binaries["native"], "extension drift")
                    require(doc.setdefault("build", current["build"]) == current["build"], "build")
                record = current["visit"]
                verify_visit(record, arm, doc["science"], i)
                visits.append(record)
                print(case, i, arm, "matched", round(record["wall"] / 1e9, 3), "s", flush=True)
            doc["rounds"].append(dict(warmup=i == 0, visits=visits))
            require(host() == info and sources() == pins and wheel(folder) == binaries, "drift")
    doc["complete"] = True
    verify(doc)
    with completed.open("xb") as stream:
        stream.write(canonical(doc) + b"\n")
    print(case, "complete", sha(completed))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
