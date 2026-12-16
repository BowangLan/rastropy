"""Prepare public draws once and run each method in an isolated process."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from design import (
    CASES,
    DESI,
    DRAWS,
    HERE,
    NOTEBOOK,
    ROOT,
    ROUTED,
    N,
    canonical,
    check,
    require,
    schedule,
    sha,
    sources,
)

from docs.benchmarks.development275.schedule import host


def prepare(task, folder):
    if task == "lens":
        source = folder / "lens.ipynb"
        require(sha(source) == NOTEBOOK, "unexpected notebook")
        return source
    source = folder / "chain.1.txt"
    require(source.stat().st_size == 249295398 and sha(source) == DESI, "unexpected chain")
    with source.open("rb") as f:
        cols = f.readline().decode().strip().lstrip("#").split()
        require(len(cols) == len(set(cols)) == 58, "column names")
        data = np.loadtxt(f, usecols=[cols.index(x) for x in ("weight", "H0", "omegam")])
    weight, h, m = data.T
    require(
        data.shape == (N, 3)
        and np.isfinite(data).all()
        and np.all((weight > 0) & (weight == np.floor(weight)))
        and weight.sum() == 882889
        and np.all((h > 65) & (h < 72) & (m > 0.26) & (m < 0.34)),
        "parameter bounds",
    )
    binary = folder / "draws.bin"
    data.tofile(binary)
    require(sha(binary) == DRAWS and sha(source) == DESI, "parsed data")
    return binary


def build(folder):
    package = folder / "site/rastropy"
    (wheel,) = (folder / "wheels").glob("*.whl")
    (native,) = package.glob("_native*.so")
    wrapper = package / "_flat_models.py"
    require(sha(wrapper) == sha(ROOT / "src/rastropy/_flat_models.py"), "wrapper")
    return dict(
        wheel=sha(wheel),
        native=sha(native),
        wrapper=sha(wrapper),
        kernel=sha(ROOT / "rust/src/flat_model.rs"),
    )


def execute(task, folder):
    require(task in CASES and __debug__, "task or interpreter")
    raw = folder / "raw"
    raw.mkdir()
    path = prepare(task, folder)
    plan = dict(task=task, host=host(), build=build(folder), sources=sources())
    record = dict(plan=plan, rounds=[])
    dest = folder / "measurements.json"
    require(not dest.exists(), "use a new experiment directory")
    for index, order in enumerate(schedule(task)):
        group = dict(index=index, order=order, entries={})
        for arm in order:
            target = raw / f"{index}-{arm}.json"
            command = [
                sys.executable,
                "-sB",
                str(HERE / "worker.py"),
                task,
                arm,
                str(path),
                str(target),
            ]
            if index == 0:
                command.append("--gate")
            imports = [str(ROOT)]
            if arm in ROUTED:
                imports.insert(0, str(folder / "site"))
            subprocess.run(
                command,
                cwd=ROOT,
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(imports)),
                check=True,
            )
            entry = json.loads(target.read_bytes())
            group["entries"][arm] = entry
            print(
                index,
                arm,
                {k: round(v["wall_ns"] / 1e9, 4) for k, v in entry["rows"].items()},
                flush=True,
            )
        stock = group["entries"]["stock"]
        first = record["rounds"][0]["entries"]["stock"] if index else stock
        for arm, entry in group["entries"].items():
            check(entry, plan, arm, index == 0, stock, first)
        require(plan["sources"] == sources() and plan["build"] == build(folder), "changed code")
        record["rounds"].append(group)
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(canonical(record) + b"\n")
        tmp.replace(dest)
        print(f"Verified {task} round {index}", flush=True)


if __name__ == "__main__":
    execute(sys.argv[1], Path(sys.argv[2]).resolve())
