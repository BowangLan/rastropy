"""Unscored differential replay of J1206 across eight CPU dispatch selections."""

import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

from study import CASES, HERE, ROOT, check, require, sha

from docs.benchmarks.development281.blas_probe import library

CORES = ("Haswell", "Sandybridge")
FLAGS = ("X86_V3", "X86_V4", "AVX512_ICL", "AVX512_SPR")
LABELS = tuple("".join(tag) for tag in itertools.product("01", repeat=3))
ARMS = ("stock", "serial", "parallel")
TEST = "medium"


def worker(tag, arm, folder):
    require("numpy" not in sys.modules and "scipy" not in sys.modules, "early import")
    os.environ["OPENBLAS_CORETYPE"] = CORES[int(tag[0])]
    import numpy as np

    a = library("numpy")
    cpu = np._core._multiarray_umath
    features = [k for k in cpu.__cpu_dispatch__ if cpu.__cpu_features__.get(k, False)]
    require("scipy" not in sys.modules, "early SciPy import")
    os.environ["OPENBLAS_CORETYPE"] = CORES[int(tag[1])]
    import scipy.linalg  # noqa: F401
    from worker import execute

    b = library("scipy")
    row = execute(TEST, arm, folder / CASES[TEST][1], True)
    require(a == library("numpy") and b == library("scipy"), "core changed")
    return dict(numpy=a, scipy=b, features=features, row=row)


def verify(doc):
    require(set(doc["profiles"]) == set(LABELS), "profile coverage")
    cpu = doc["cpus"]
    require(cpu == sorted(set(cpu)) and 2 <= len(cpu) <= 4, "CPU groups")
    binary = doc["binary"]
    require(len(binary) == 64, "build")
    packages = {}
    for tag, rows in doc["profiles"].items():
        require(set(rows) == set(ARMS), "incomplete profile")
        first = rows["stock"]["row"]
        for arm, visit in rows.items():
            for k, name in enumerate(("numpy", "scipy")):
                info = visit[name]
                require(info["core"] == CORES[int(tag[k])], "requested BLAS")
                require(info["library"] == packages.setdefault(name, info["library"]), "BLAS build")
            require(visit["features"] == (["X86_V3"] if tag[2] == "0" else []), "NumPy dispatch")
            row = visit["row"]
            require(row["cpus"] == (cpu if arm == "parallel" else cpu[:1]), "affinity")
            check(TEST, arm, row, first, True, binary)


def collect(folder):
    cpus = sorted(os.sched_getaffinity(0))[:4]
    require(len(cpus) >= 2, "two or more logical processors")
    source = {k: sha(HERE / k) for k in ("profiles.py", "worker.py", "study.py")}
    profiles = {}
    for tag in LABELS:
        rows = profiles[tag] = {}
        for arm in ARMS:
            chosen = cpus if arm == "parallel" else cpus[:1]
            imports = [str(ROOT)] if arm == "stock" else [str(ROOT / "src"), str(ROOT)]
            env = dict(
                os.environ,
                PYTHONPATH=os.pathsep.join(imports),
                NPY_DISABLE_CPU_FEATURES=",".join(FLAGS[1 - int(tag[2]) :]),
            )
            args = [
                "taskset",
                "-c",
                ",".join(map(str, chosen)),
                sys.executable,
                "-Bs",
                str(Path(__file__).resolve()),
                str(folder),
                tag,
                arm,
            ]
            rows[arm] = json.loads(subprocess.check_output(args, env=env))
            print(
                tag,
                arm,
                rows[arm]["row"]["result"]["grid"]["sha256_c"],
                file=sys.stderr,
                flush=True,
            )
    binary = profiles["000"]["serial"]["row"]["native"]
    doc = dict(cpus=cpus, binary=binary, sources=source, profiles=profiles)
    verify(doc)
    return doc


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    data = worker(*sys.argv[2:], folder) if len(sys.argv) > 2 else collect(folder)
    print(json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")))
