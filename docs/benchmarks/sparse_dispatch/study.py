"""Pair original Astropy with two dispatchers using the same Rust binary."""

import random
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.variability import study as survey
from docs.benchmarks.variability import verify as published

HERE = Path(__file__).resolve().parent
BASELINE = "dbea6ac00e8c70537d7c09e3a935498d5f30756c"
DISPATCH = "src/rastropy/stats/_events.py"
EARLIER = "798fe780e9be1c04c7131ccd3ee5b641167a67eb132377515fb8dd3a95c81d87"
SEED = 3882026
ARM = dict(
    stock=None,
    control=None,
    earlier="prior",
    previous="prior",
    rust="current",
    repeat="current",
)
PAIRS = {
    "current": ("stock", "control", "rust", "repeat"),
    "change": ("earlier", "previous", "rust", "repeat"),
    "original": ("stock", "control", "earlier", "previous"),
}
FILES = (
    *survey.FILES,
    "docs/benchmarks/variability/verify.py",
    "docs/benchmarks/record_checks.py",
    *(f"docs/benchmarks/variability/{tier}.json" for tier in published.HASHES),
    ".github/workflows/sparse-dispatch.yml",
    *(
        f"docs/benchmarks/sparse_dispatch/{name}"
        for name in ("METHOD.md", "sources.txt", "study.py", "run.py", "measure.sh")
    ),
)


def sources():
    names = (HERE / "sources.txt").read_text().splitlines()
    require(names == sorted(set(names)), "source inventory")
    hashes = {p: sha(ROOT / p) for p in (*FILES, *names)}
    require(hashes["docs/benchmarks/variability/neowise.csv"] == survey.SHA, "W1 input")
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def schedule(tier):
    # Preserve all 8, 20 or 100 draws. A final partial square still visits
    # each position and each ordered neighbor pair at most once.
    n = 4 * survey.SIZES[tier][1]
    rng = random.Random(SEED)
    workers = list(ARM)
    order = []
    while len(order) < n:
        rng.shuffle(workers)
        rows = [[workers[(i + j) % 6] for j in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(rows)
        order.extend(rows[: n - len(order)])
    bounds = {n // 6, (n + 5) // 6}
    for col in zip(*order, strict=True):
        counts = Counter(col)
        require(all(counts[k] in bounds for k in ARM), "position imbalance")
    pairs = Counter(p for row in order for p in pairwise(row))
    require(all(pairs[p] in bounds for p in permutations(ARM, 2)), "neighbor imbalance")
    return [list(ARM), *order]


def reference(tier):
    if tier == "smoke":
        return None
    saved = published.read(tier)
    return [r["outcome"] for r in saved["rounds"]]


def check_round(row, tier, i, order, expected):
    require(set(row) == {"order", "draw", "warmup", "outcome", "arms"}, "round")
    require(set(row["arms"]) == set(ARM), "six workers")
    if expected is not None:
        require(row["outcome"] == expected[i], "changed survey or detection")
    # Apply the original four-worker validator to each stock/accelerator pair.
    for label in ("current", "original"):
        group = zip(survey.ARMS, PAIRS[label], strict=True)
        arms = {key: row["arms"][name] for key, name in group}
        survey.verify_round(dict(row, arms=arms), tier, i, order)


def verify(doc):
    tier = doc["tier"]
    require(doc["complete"] is True and tier in survey.SIZES, "complete")
    require(doc["size"] == survey.n_sources(tier), "population")
    require(doc["baseline"] == BASELINE and doc["dispatch"]["prior"] == EARLIER, "baseline")
    require(doc["dispatch"]["current"] != EARLIER, "identical dispatchers")
    require(set(doc["dispatch"]) == {"current", "prior"}, "two dispatchers")
    require(set(doc["binaries"]) == {"wheel", "native"}, "one Rust build")
    host = doc["host"]
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "runtime")
    require(host["python"] == "3.12.16" and "x86_64" in host["platform"], "Python or CPU")
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    workers = doc["workers"]
    require(set(workers) == set(ARM) and len({w["pid"] for w in workers.values()}) == 6, "workers")
    stock = workers["stock"]
    modules = {"astropy.stats.bayesian_blocks", "numpy._core._multiarray_umath"}
    require(set(stock["reference"]) == modules, "module names")
    for group in (doc["dispatch"], doc["binaries"], stock["reference"]):
        require(all(re.fullmatch("[a-f0-9]{64}", h) for h in group.values()), "digests")
    for name, engine in ARM.items():
        w = workers[name]
        require(w["host"] == host and w["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
        require(w["template"] == stock["template"] and w["reference"] == stock["reference"], "data")
        if engine:
            require(w["native"] == doc["binaries"]["native"], "extension")
            b = w["build"]
            require(b == workers["rust"]["build"] and b["profile"] == "release", "release")
            require(b["opt_level"] == "3" and b["kernel_threads"] == 1, "optimization")
            require(not b["debug_assertions"] and not b["fast_math"], "math")
        else:
            require(w["native"] is w["build"] is None, "reference isolation")
    expected = reference(tier)
    inputs = set()
    high = dict.fromkeys(ARM, 0)
    for i, (row, order) in enumerate(zip(doc["rounds"], schedule(tier), strict=True)):
        check_round(row, tier, i, order, expected)
        require(row["outcome"]["input"] not in inputs, "repeated simulation")
        inputs.add(row["outcome"]["input"])
        for name, arm in row["arms"].items():
            require(arm["kib"] >= high[name], "decreasing peak RSS")
            high[name] = arm["kib"]
