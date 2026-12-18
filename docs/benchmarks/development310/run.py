"""Run a preflight and eight balanced single-CPU rounds in fresh processes."""

import json
import os
import subprocess
import sys
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, SEED, host, orders, require, sha
from docs.benchmarks.development279.run import build, encode

HERE = Path(__file__).resolve().parent
PRIOR = "fc711eef48cd57051ff62a2a1465ad7b260c2ff8"
ARMS = ("stock", "control", "previous", "current")
CASES = ("gallery", "medium", "large", "super")
SOURCE = "98dbefe0f388739236f2321d6fc736b57d27209f869005fd27fa904aff5ed208"
FITS = "49bda3ad85bb83825d76b0cccc6a3aae5662d9106a208d0f9d7ceb9c97e3abe4"
SOLAR = HERE.parent / "development279"


def schedule():
    return [list(ARMS), *orders(ARMS, 2)]


def sources():
    paths = [HERE / name for name in ("run.py", "worker.py", "measure.sh", "METHOD.md")] + [
        SOLAR / name
        for name in ("run.py", "worker.py", "consumer/uv.lock", "consumer/pyproject.toml")
    ]
    paths += [
        ROOT / name
        for name in (
            "rust/src/geometry.rs",
            "rust/src/lib.rs",
            "src/rastropy/_geometry.py",
            "src/rastropy/__init__.py",
            ".github/workflows/solar-translation.yml",
            "Cargo.lock",
            "Cargo.toml",
            "build.rs",
            "pyproject.toml",
            "uv.lock",
            "docs/benchmarks/development275/schedule.py",
        )
    ]
    return {str(path.relative_to(ROOT)): sha(path) for path in paths}


def validate(entry, arm, gate, first, plan):
    built = plan["builds"].get(arm, {})
    require(
        entry["arm"] == arm
        and entry["gate"] is gate
        and entry["cpus"] == plan["host"]["cpus"]
        and entry["native"] == built.get("native")
        and entry["wrapper"] == built.get("wrapper")
        and entry["versions"] == first["versions"]
        and set(entry["series"]) == set(CASES),
        "worker identity",
    )
    for name in CASES:
        row = entry["series"][name]
        truth = first["series"][name]
        for k in ("wall_ns", "cpu_ns", "peak_kib"):
            require(type(row[k]) is int and row[k] > 0, f"{name} clock or RSS")
        require(row["arrays"] == truth["arrays"], f"{name} output")
        expected = []
        if gate and arm == "current":
            expected = [
                [
                    "coordinates.CartesianRepresentation.add",
                    "rust",
                    "xyz",
                    33 if name == "gallery" else 1,
                ]
            ]
            if name == "gallery":
                expected.append(["coordinates.CartesianRepresentation.sub", "rust", "xyz", 11])
        if name == "gallery":
            for k in ("counts", "warnings", "output"):
                require(row[k] == truth[k], f"gallery {k}")
            require(row["checkpoints"] == (truth["checkpoints"] if gate else []), "gallery state")
            if gate and arm in ("previous", "current"):
                calls = row["calls"]
                require(
                    {"to_cartesian", "from_cartesian", "transform"}
                    <= {k.split(".")[-1] for k, b, _, n in calls if b == "rust" and n > 0},
                    "geometry dispatch",
                )
                changed = [r for r in calls if r[0].split(".")[-1] in ("add", "sub")]
                require(changed == expected, "translation dispatch")
                continue
        require(row["calls"] == expected, f"{name} trace")


def run(folder):
    raw = folder / "raw"
    raw.mkdir()
    require(
        sha(folder / "inputs/example.py") == SOURCE
        and sha(folder / "inputs/AIA20110607_063302_0171_lowres.fits") == FITS,
        "input hashes",
    )
    binaries = {a: build(folder, a) for a in ARMS[2:]}
    plan = dict(
        host=host(),
        prior=PRIOR,
        source=SOURCE,
        sample=FITS,
        seed=SEED,
        builds=binaries,
        sources=sources(),
        grids=json.loads((folder / "grids.json").read_bytes()),
    )
    record = dict(plan=plan, rounds=[])
    for index, order in enumerate(schedule()):
        entries = {}
        for arm in order:
            path = raw / f"{index}-{arm}.json"
            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT)
            if arm in binaries:
                env["PYTHONPATH"] = str(folder / arm) + os.pathsep + str(ROOT)
            subprocess.run(
                [
                    sys.executable,
                    "-sB",
                    str(HERE / "worker.py"),
                    str(folder),
                    str(path),
                    arm,
                    str(index),
                ],
                env=env,
                check=True,
                cwd=ROOT,
            )
            entries[arm] = json.loads(path.read_bytes())
        first = record["rounds"][0]["entries"]["stock"] if index else entries["stock"]
        for arm in ARMS:
            validate(entries[arm], arm, not index, first, plan)
        record["rounds"].append(dict(index=index, order=order, entries=entries))
        require(sources() == plan["sources"], "sources changed")
        dest = folder / "measurements.json"
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(encode(record) + b"\n")
        tmp.replace(dest)
        print("Verified round", index, flush=True)
    require({a: build(folder, a) for a in ARMS[2:]} == binaries, "builds changed")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
