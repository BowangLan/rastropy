"""Stop at the first changed observation. Keep every completed visit."""

import os
import subprocess
import sys
from pathlib import Path

from study import (
    GUIDES,
    HERE,
    ROOT,
    arms,
    check_files,
    digest,
    encode,
    files,
    manifest,
    orders,
    read,
    require,
    schedule,
    sha,
)


def run(folder, task):
    require(__debug__ and not (folder / "run.json").exists(), "fresh run")
    check_files(folder, task)
    (wheel,) = (folder / "wheels").glob("*.whl")
    (module,) = (folder / "site/rastropy").glob("_native*.so")
    plan = orders(task)
    record = dict(
        task=task,
        host=schedule.host(),
        sources=manifest(),
        inputs=files(task),
        wheel=sha(wheel),
        native=sha(module),
        rounds=[],
        baseline={},
        complete=False,
    )

    def checkpoint():
        temp = folder / "writing.tmp"
        temp.write_bytes(encode(record) + b"\n")
        temp.replace(folder / "run.json")

    checkpoint()
    for i, order in enumerate(plan):
        group = dict(index=i, order=order, samples={})
        record["rounds"].append(group)
        for arm in order:
            dest = folder / f"visit-{i:02}-{arm}.json"
            subprocess.run(
                [
                    sys.executable,
                    "-Bs",
                    str(HERE / "worker.py"),
                    str(folder),
                    task,
                    arm,
                    str(i),
                    str(dest),
                ],
                cwd=ROOT,
                check=True,
                env=dict(os.environ, PYTHONPATH=str(ROOT)),
            )
            visit = read(dest)
            group["samples"][arm] = visit
            require(visit["arm"] == arm and visit["gate"] == (i == 0), "visit identity")
            require(visit["cpus"] == record["host"]["cpus"], "affinity")
            require(
                visit["binary"] == (record["native"] if arm in ("previous", "current") else None),
                "binary",
            )
            for name, row in visit["rows"].items():
                observed = row.pop("observed")
                if i == 0 and arm == arms(task)[0]:
                    record["baseline"][name] = observed
                expected = record["baseline"][name]
                diff = [
                    k
                    for k in expected.keys() | observed.keys()
                    if expected.get(k) != observed.get(k)
                ]
                require(
                    expected == observed and digest(observed) == row["digest"],
                    f"{task}/{name} changed {diff}",
                )
                if not i and arm == "current":
                    hits = [
                        k
                        for k, route, _, n in row["dispatch"]
                        if k.startswith("spectral_cube.") and route == "rust" and n == 1
                    ]
                    require(
                        len(hits) == (2 if task in GUIDES else 3), "missing native moments " + name
                    )
                require(not i or not row["dispatch"], "tracing in measured row")
            print(
                task,
                i,
                arm,
                [round(row["ns"]["total"] / 1e9, 3) for row in visit["rows"].values()],
                flush=True,
            )
            checkpoint()
    check_files(folder, task)
    require(manifest() == record["sources"] and sha(module) == record["native"], "sources")
    record["complete"] = True
    checkpoint()


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
