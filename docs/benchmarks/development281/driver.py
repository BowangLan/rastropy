"""Isolated workers with the same data selection and order as study 280."""

import json
import os
import subprocess
import sys
from pathlib import Path

from protocol import (
    CASES,
    COMPRESSED,
    HERE,
    ROOT,
    SCOPED,
    WRAPPERS,
    Z,
    check,
    prior,
    require,
    sha,
    sources,
)
from run import prepare as load_previous

from benchmarks.prepare_sdss_dr7 import parse
from docs.benchmarks.development275.schedule import host

canonical = prior.canonical
schedule = prior.schedule


def prepare(task, folder):
    if task != "sdss":
        return load_previous(task, folder)
    z, _ = parse(folder / "sdss-dr7qso.dat.gz", COMPRESSED)
    path = folder / "quasars.bin"
    z.astype("<f8").tofile(path)
    require(sha(path) == Z, "SDSS projection")
    return path


def build(folder):
    package = folder / "site/rastropy"
    (wheel,) = (folder / "wheels").glob("*.whl")
    (native,) = package.glob("_native*.so")
    wrappers = {k: sha(package / k) for k in WRAPPERS}
    require(wrappers == {k: sha(ROOT / "src/rastropy" / k) for k in WRAPPERS}, "wrappers")
    return dict(
        wheel=sha(wheel),
        native=sha(native),
        wrappers=wrappers,
        kernel=sha(ROOT / "rust/src/distance_scales.rs"),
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
            imports = [str(ROOT), str(prior.HERE)]
            if arm in SCOPED:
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
