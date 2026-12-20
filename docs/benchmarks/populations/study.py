"""Balanced method comparisons for real light curves, arrival times and controlled signals."""

import random
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.populations.archive import SHA256, names

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "rust", "repeat")
ACCELERATED = ("rust", "repeat")
THRESHOLD = ("threshold", "again")
SEED = 3822026
OBSERVED = dict(low=1, flare=1, binary=1, agn=1, xray=2, wise=2)
SIMULATED = dict(noise=10, excursion=10, frequent=10)
COUNTS = dict(**OBSERVED, **SIMULATED, gj1243=123)
CLOCKS = ("wall", "cpu", "fit_wall", "fit_cpu")
STACK = ["3.12.16", "7.2.4", "2.5.5", "1.18.1"]
FILES = (
    "Cargo.lock",
    "Cargo.toml",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    ".github/workflows/stellar-blocks.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/variability/neowise.py",
    "docs/benchmarks/variability/neowise.csv",
    "docs/benchmarks/variability/study.py",
    "examples/kepler_blocks.py",
    "examples/neowise_blocks.py",
    "examples/sparse_survey.py",
    "examples/stellar_blocks.py",
    "examples/flare_recovery.py",
    *(
        f"docs/benchmarks/populations/{name}"
        for name in (
            "METHOD.md",
            "sources.txt",
            "archive.py",
            "study.py",
            "run.py",
            "visit.py",
            "measure.sh",
        )
    ),
)


def sources():
    paths = (HERE / "sources.txt").read_text().splitlines()
    require(paths == sorted(set(paths)), "source list")
    hashes = {p: sha(ROOT / p) for p in (*FILES, *paths)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def arms(case):
    require(case in COUNTS, "unknown case")
    return ARMS + THRESHOLD if case == "gj1243" else ARMS


def schedule(case):
    workers = list(arms(case))
    result = [workers.copy()]
    rng = random.Random(SEED)
    offsets = (0, 1, 5, 2, 4, 3) if len(workers) == 6 else (0, 1, 3, 2)
    n = len(offsets)
    for _ in range((24 if case in OBSERVED else 12) // n):
        rng.shuffle(workers)
        rows = [[workers[(i + j) % n] for j in offsets] for i in range(n)]
        rng.shuffle(rows)
        require(
            all(Counter(col) == Counter(workers) for col in zip(*rows, strict=True)), "positions"
        )
        require(
            Counter(p for row in rows for p in pairwise(row)) == Counter(permutations(workers, 2)),
            "neighbor balance",
        )
        result.extend(rows)
    return result


def verify_outcome(outcome, case):
    expected = {"blocks"} | ({"threshold"} if case == "gj1243" else set())
    require(set(outcome) == expected, "methods")
    blocks = outcome["blocks"]
    require(len(blocks["blocks"]) == COUNTS[case] and min(blocks["blocks"]) >= 1, "partitions")
    for method, values in outcome.items():
        fingerprints = ["input", "ecsv"]
        keys = {"input", "ecsv", "rows"}
        if method == "blocks":
            fingerprints.append("edges")
            keys.update(("blocks", "edges", "hits_missed_extra"))
        if case == "gj1243":
            fingerprints.append("candidates")
            keys.update(("candidates", "score"))
            score = values["score"]
            require(
                score["predictions"] == values["rows"]
                and score["catalog"] == 6107
                and score["peaks_outside"] == 10
                and score["matches"] <= min(score["predictions"], score["catalog"])
                and 0 <= score["strict"] <= score["matches"]
                and 0 <= score["shifted"] <= min(score["catalog"], score["shifted_candidates"]),
                "catalog comparison",
            )
            for p, q in (("four", "fewer"), ("long", "short"), ("complex", "classical")):
                require(
                    all(0 <= a <= b for a, b in (score[p], score[q]))
                    and [sum(vals) for vals in zip(score[p], score[q], strict=True)]
                    == [score["matches"], score["catalog"]],
                    "stratification",
                )
        else:
            require(values["rows"] == sum(values["blocks"]), "saved intervals")
        require(set(values) == keys, "outcome schema")
        require(all(len(values[k]) == 64 for k in fingerprints), "array and file fingerprints")
        require(values["input"] == blocks["input"], "different photometry")
    counts = blocks["hits_missed_extra"]
    if case in SIMULATED:
        n = {"noise": 0, "excursion": 2, "frequent": 99}[case]
        for (k, m, x), b in zip(counts, blocks["blocks"], strict=True):
            require(min(k, m, x) >= 0 and k + m == n and k + x == b - 1, "known changes")
    else:
        require(counts == [], "unexpected truth labels")


def verify_round(frame, ref, case, index, order):
    require(frame["order"] == order and frame["index"] == index, "paired order")
    require(frame["warmup"] is (index == 0), "warmup flag")
    require(set(frame["arms"]) == set(arms(case)), "workers")
    for arm, row in frame["arms"].items():
        threshold = arm in THRESHOLD
        target = ref["threshold" if threshold else "blocks"]
        require(
            row["digest"] == digest(canonical(target)), "input, partition, output or score changed"
        )
        require(row["rust"] == (COUNTS[case] if arm in ACCELERATED else 0), "dispatch")
        require(set(row) == {"digest", "rust", "kib", "timings"}, "sample schema")
        require(type(row["kib"]) is int and row["kib"] > 0, "peak RSS")
        t = row["timings"]
        require(set(t) == set(CLOCKS[:2] if threshold else CLOCKS), "clock schema")
        require(all(type(v) is int and v > 0 for v in t.values()), "timings")
        require(
            threshold or (t["wall"] >= t["fit_wall"] and t["cpu"] >= t["fit_cpu"]), "nested clocks"
        )


def verify(doc):
    require(doc["complete"] is True, "completion")
    case = doc["case"]
    require(doc["inputs"] == {p: SHA256[p] for p in names(case)}, "archive inputs")
    verify_outcome(doc["outcome"], case)
    workers = doc["workers"]
    require(set(workers) == set(arms(case)), "missing worker")
    require(len({v["pid"] for v in workers.values()}) == len(workers), "independence")
    for arm, worker in workers.items():
        require(worker["host"] == doc["host"], "machine")
        require(worker["reference"] == workers["stock"]["reference"], "reference")
        require(worker["versions"] == STACK, "runtime")
        require(worker["input"] == doc["outcome"]["blocks"]["input"], "preparation")
        if arm in ACCELERATED:
            require(worker["build"] == workers["rust"]["build"], "build")
            require(
                worker["build"]["profile"] == "release" and not worker["build"]["fast_math"],
                "optimization",
            )
            require(worker["native"] == doc["binaries"]["native"], "extension")
        else:
            require(worker["build"] is worker["native"] is None, "stock isolation")
    for i, (frame, order) in enumerate(zip(doc["rounds"], schedule(case), strict=True)):
        verify_round(frame, doc["outcome"], case, i, order)
