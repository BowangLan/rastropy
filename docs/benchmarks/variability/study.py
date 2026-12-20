"""Fixed population sizes, comparisons and acceptance rules for sparse light curves."""

from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.development309.run import canonical, digest
from examples.sparse_survey import LENGTHS

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "rust", "repeat")
ACCELERATED = ("rust", "repeat")
SEED = 3812026
# Curves per length per round, number of four-round balanced blocks.
SIZES = {"smoke": (20, 1), "medium": (400, 2), "large": (2000, 5), "super": (4000, 25)}
CLOCKS = ("wall", "cpu", "fit_wall", "fit_cpu")
SHA = "855ef0c32323007f8eb4b4b96cfcf5ccbf53c24272ca644f83b776e090418adc"
FILES = (
    "Cargo.lock",
    "Cargo.toml",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    ".github/workflows/sparse-survey.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "examples/neowise_blocks.py",
    "examples/sparse_survey.py",
    *(
        f"docs/benchmarks/variability/{name}"
        for name in (
            "METHOD.md",
            "PROOF.md",
            "sources.txt",
            "neowise.csv",
            "neowise.py",
            "study.py",
            "run.py",
            "visit.py",
            "measure.sh",
        )
    ),
)


def sources():
    names = (HERE / "sources.txt").read_text().splitlines()
    require(names == sorted(set(names)), "source list")
    hashes = {p: sha(ROOT / p) for p in (*FILES, *names)}
    require(hashes["docs/benchmarks/variability/neowise.csv"] == SHA, "NEOWISE input")
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def schedule(tier):
    _, blocks = SIZES[tier]
    order = orders(ARMS, blocks)
    for i in range(0, len(order), 4):
        rows = order[i : i + 4]
        require(all(Counter(col) == Counter(ARMS) for col in zip(*rows, strict=True)), "positions")
        require(
            Counter(p for row in rows for p in pairwise(row)) == Counter(permutations(ARMS, 2)),
            "neighbor balance",
        )
    return [list(ARMS), *order]


def n_sources(tier):
    size, blocks = SIZES[tier]
    return size * len(LENGTHS) * 4 * blocks


def verify_counts(counts, size):
    # Cell zero is the null and the other 15 are per shape and amplitude.
    totals = [size // 4] + [size // 20] * 15
    require(set(counts) == {"split", "flag", "hit", "edges"}, "metrics")
    require(type(counts["edges"]) is int and counts["edges"] >= 2 * size, "edge count")
    require(counts["hit"][0] == 0, "quiet label")
    for n, a, b, c in zip(totals, counts["split"], counts["flag"], counts["hit"], strict=True):
        require(all(type(z) is int for z in (a, b, c)) and n >= a >= b >= c >= 0, "classification")


def verify_round(frame, tier, index, order):
    size = SIZES[tier][0]
    require(frame["order"] == order and frame["draw"] == index, "paired order")
    require(frame["warmup"] is (index == 0), "warmup flag")
    outcome = frame["outcome"]
    require(set(outcome) == {"input", "output", "counts"}, "outcome")
    require(all(len(outcome[k]) == 64 for k in ("input", "output")), "digest")
    expected = digest(canonical(outcome))
    for n, counts in zip(LENGTHS, outcome["counts"], strict=True):
        verify_counts(counts, size)
        require(counts["edges"] <= n * size, "all-singleton limit")
    require(set(frame["arms"]) == set(ARMS), "workers")
    for arm, row in frame["arms"].items():
        require(row["digest"] == expected, "population, edges, state or recovery drift")
        require(row["rust"] == (size * len(LENGTHS) if arm in ACCELERATED else 0), "dispatch")
        require(set(row) == {"digest", "rust", "kib", "timings"}, "sample schema")
        require(type(row["kib"]) is int and row["kib"] > 0, "peak RSS")
        for _, values in zip(LENGTHS, row["timings"], strict=True):
            require(len(values) == 4 and all(type(v) is int and v > 0 for v in values), "clocks")
            require(values[0] >= values[2] and values[1] >= values[3], "nested clocks")


def verify(doc):
    require(doc["complete"] is True, "completion")
    tier = doc["tier"]
    require(doc["size"] == n_sources(tier), "population")
    workers = doc["workers"]
    require(set(workers) == set(ARMS) and len({v["pid"] for v in workers.values()}) == 4, "workers")
    for arm, worker in workers.items():
        require(worker["host"] == doc["host"], "machine")
        require(worker["reference"] == workers["stock"]["reference"], "reference")
        require(worker["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "runtime")
        require(worker["template"] == workers["stock"]["template"], "template")
        if arm in ACCELERATED:
            require(worker["build"] == workers["rust"]["build"], "build")
            require(
                worker["build"]["profile"] == "release" and not worker["build"]["fast_math"],
                "optimization",
            )
            require(worker["native"] == doc["binaries"]["native"], "extension")
        else:
            require(worker["build"] is worker["native"] is None, "stock isolation")
    inputs = set()
    for i, (frame, order) in enumerate(zip(doc["rounds"], schedule(tier), strict=True)):
        verify_round(frame, tier, i, order)
        require(frame["outcome"]["input"] not in inputs, "repeated simulation")
        inputs.add(frame["outcome"]["input"])
