"""Balanced paired trial design for stock, reverse and adaptive Gaussian fits."""

import json
import random
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.populations import archive
from docs.benchmarks.populations import study as base

HERE = Path(__file__).resolve().parent
BASELINE = "42fe87920c882906e79be1a7551668c23a8d4e97"
KERNEL = "c1e5f6c0676a12e77bfb386b18e1a9d75e967a600fac989c8f1260b4dbdab57c"
ARM = dict(
    stock=None,
    control=None,
    reverse="reverse",
    previous="reverse",
    rust="adaptive",
    repeat="adaptive",
)
SEED = 3872026
LONG = ("quiet50", "dip50")
BATCH = {
    **dict.fromkeys(("low", "flare", "binary", "agn"), 8),
    **dict.fromkeys(("noise", "excursion", "frequent"), 3),
    "gj1243": 1,
    "quiet50": 1,
    "dip50": 1,
}
CASES = tuple(BATCH)
FILES = (
    *base.FILES,
    ".github/workflows/gaussian-pruning.yml",
    *(
        f"docs/benchmarks/gaussian_pruning/{name}"
        for name in ("METHOD.md", "sources.txt", "study.py", "run.py", "long.py", "measure.sh")
    ),
    *(f"docs/benchmarks/populations/{name}.json" for name in CASES if name not in LONG),
)


def sources():
    names = (HERE / "sources.txt").read_text().splitlines()
    require(names == sorted(set(names)), "source inventory")
    hashes = {p: sha(ROOT / p) for p in (*FILES, *names)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def inputs(folder, case):
    require(case in BATCH, "unknown workload")
    return {} if case in LONG else archive.check(folder, case)


def schedule():
    rng = random.Random(SEED)
    workers = list(ARM)
    order = [workers.copy()]
    for _ in range(2):
        rng.shuffle(workers)
        rows = [[workers[(i + j) % 6] for j in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(rows)
        require(
            all(Counter(col) == Counter(workers) for col in zip(*rows, strict=True)), "positions"
        )
        require(
            Counter(p for r in rows for p in pairwise(r)) == Counter(permutations(workers, 2)),
            "neighbor balance",
        )
        order.extend(rows)
    return order


def verify_outcome(case, outcome):
    if case not in LONG:
        saved = json.loads((base.HERE / f"{case}.json").read_bytes())
        base.verify(saved)
        require(outcome == saved["outcome"]["blocks"], "differs from original population study")
        return
    require(set(outcome) == {"input", "edges", "ecsv", "rows", "indices", "truth"}, "long series")
    for key in ("input", "edges", "ecsv"):
        require(re.fullmatch("[0-9a-f]{64}", outcome[key]), "digest")
    ids = outcome["indices"]
    require(ids == sorted(set(ids)) and ids[0] == 0 and ids[-1] == 50000, "boundaries")
    require(outcome["rows"] == len(ids) - 1, "edge buffer")
    require(outcome["truth"] == ([23500, 23680] if case == "dip50" else []), "injection")


def verify_frame(case, row, checksum, i):
    require(set(row) == {"index", "warmup", "order", "arms"}, "frame fields")
    require(row["index"] == i and row["warmup"] is (i == 0), "schedule")
    require(row["order"] == schedule()[i] and set(row["arms"]) == set(ARM), "pairing")
    for arm, visits in row["arms"].items():
        expected = base.COUNTS.get(case, 1) if ARM[arm] else 0
        require(len(visits) == BATCH[case], "batch size")
        for v in visits:
            require(set(v) == {"rust", "kib", "digest", "timings"}, "visit fields")
            require(v["digest"] == checksum and v["rust"] == expected, "output or dispatch")
            require(type(v["kib"]) is int and v["kib"] > 0, "peak memory")
            times = v["timings"]
            require(set(times) == set(base.CLOCKS), "clock names")
            require(all(type(x) is int and x > 0 for x in times.values()), "clock values")
            for c in ("wall", "cpu"):
                require(times[c] > times["fit_" + c], "clock ordering")


def verify(doc):
    require(doc["complete"] is True and doc["case"] in BATCH, "completed study")
    require(
        doc["baseline"] == BASELINE and doc["reverse_sha256"] == KERNEL, "previous implementation"
    )
    case = doc["case"]
    host = doc["host"]
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "runtime")
    require(host["python"] == base.STACK[0] and "x86_64" in host["platform"], "platform")
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    data = {} if case in LONG else {k: archive.SHA256[k] for k in archive.names(case)}
    require(doc["inputs"] == data, "input files")
    verify_outcome(case, doc["outcome"])
    binary = doc["binaries"]
    require(set(binary) == {"reverse", "adaptive"}, "two builds")
    for name in ("native", "wheel"):
        hashes = {b[name] for b in binary.values()}
        require(len(hashes) == 2 and all(re.fullmatch("[a-f0-9]{64}", s) for s in hashes), "builds")
    workers = doc["workers"]
    require(
        set(workers) == set(ARM) and len({w["pid"] for w in workers.values()}) == 6, "isolation"
    )
    for arm, engine in ARM.items():
        w = workers[arm]
        require(w["host"] == host and w["versions"] == base.STACK, "machine and versions")
        require(w["reference"] == workers["stock"]["reference"], "reference files")
        require(w["input"] == doc["outcome"]["input"], "input bytes or layout")
        if engine:
            require(w["native"] == binary[engine]["native"], "installed extension")
            build = w["build"]
            require(build["profile"] == "release" and build["opt_level"] == "3", "build options")
            require(not build["debug_assertions"] and not build["fast_math"], "release arithmetic")
            require(
                build == workers["rust"]["build"] and build["kernel_threads"] == 1, "matching build"
            )
        else:
            require(w["native"] is w["build"] is None, "stock isolation")
    require(len(doc["rounds"]) == 13, "12 complete pairs and one warmup")
    for i, row in enumerate(doc["rounds"]):
        verify_frame(case, row, digest(canonical(doc["outcome"])), i)
