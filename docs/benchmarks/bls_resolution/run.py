"""Check each process and retain a journal even when a later visit fails."""

import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from docs.benchmarks.bls_resolution import study
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical


def installed(folder):
    (wheel,) = folder.glob("*.whl")
    require(sha(wheel) == study.WHEEL, "download mismatch")
    site = folder / "site"
    with ZipFile(wheel) as z:
        for name in z.namelist():
            if name.startswith("rastropy/"):
                require((site / name).read_bytes() == z.read(name), "installed package")
    (lib,) = (site / "rastropy").glob("_native.*.so")
    require(sha(lib) == study.NATIVE, "native build")
    return sha(wheel)


def execute(folder, index, arm, mode):
    roots = [ROOT]
    if arm in study.RUST:
        roots.insert(0, folder / "site")
    result = subprocess.run(
        [
            sys.executable,
            "-BsP",
            "-m",
            "docs.benchmarks.bls_resolution.worker",
            str(index),
            arm,
            str(folder),
            mode,
        ],
        cwd=folder,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, roots))),
        stdout=subprocess.PIPE,
        check=True,
    )
    payload = json.loads(result.stdout)
    require(result.stdout == canonical(payload) + b"\n", "worker output")
    return payload


def run(folder, index, practice=False):
    require(__debug__ and "rastropy" not in sys.modules, "isolated driver")
    raw = folder / "records"
    raw.mkdir(exist_ok=True)
    mode = "practice" if practice else "full"
    key = "practice" if practice else f"density{index:02d}"
    target = raw / (key + ".json")
    require(not target.exists(), "existing record")
    flags = [
        set(x.split(":", 1)[1].split())
        for x in Path("/proc/cpuinfo").read_text().splitlines()
        if x.startswith("flags")
    ]
    require(flags and all({"avx2", "fma"} <= f for f in flags), "processor")
    doc = dict(
        name=study.TARGETS[index],
        index=index,
        practice=practice,
        complete=False,
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        shard=index % study.PARTS,
        host=host(),
        features=["avx2", "fma"],
        sources=study.sources(),
        order=study.PLAN[index],
        records={},
        visits=[],
        wheel=installed(folder),
    )
    with (raw / (key + ".jsonl")).open("xb") as journal:
        journal.write(canonical(doc) + b"\n")
        for arm in doc["order"]:
            journal.flush()
            print(index, "running", arm, flush=True)
            response = execute(folder, index, arm, mode)
            journal.write(canonical(response) + b"\n")
            journal.flush()
            require(host() == response["host"] == doc["host"], "host change")
            require(
                installed(folder) == doc["wheel"] and study.sources() == doc["sources"], "inputs"
            )
            for field in ("stack", "initial"):
                require(doc.setdefault(field, response[field]) == response[field], field)
            if arm in study.RUST:
                require(doc.setdefault("build", response["build"]) == response["build"], "build")
            else:
                require(response["build"] is None, "unexpected acceleration")
            require(set(response["records"]) == set(study.keys(arm)), "frequencies")
            for part, record in response["records"].items():
                before = doc["records"].setdefault(part, record)
                require(canonical(before) == canonical(record), "scientific mismatch " + part)
            study.verify_visit(response["visit"], arm, doc["records"])
            doc["visits"].append(response["visit"])
            print(index, arm, "verified", flush=True)
    doc["complete"] = True
    study.verify(doc, index, practice)
    with target.open("xb") as f:
        f.write(canonical(doc) + b"\n")
    print(key, "complete", sha(target), flush=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    arg = sys.argv[2]
    if arg == "practice":
        run(folder, 0, True)
    else:
        shard = int(arg)
        require(0 <= shard < study.PARTS, "shard")
        for i in range(shard, len(study.TARGETS), study.PARTS):
            run(folder, i)
