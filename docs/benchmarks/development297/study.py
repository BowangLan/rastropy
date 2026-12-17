"""Fixed proposal workloads, pairing, input inventory and acceptance criteria."""

import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development289.study import CASES, CHAINS, LENS
from docs.benchmarks.development295 import study as previous

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "previous", "serial", "parallel")
BATCH = ("serial", "parallel")
ROUTED = ("previous", *BATCH)
WRAPPERS = (*previous.WRAPPERS, "_lens_ensembles.py")
STATIC = (
    *previous.STATIC,
    "docs/benchmarks/development295/study.py",
    "examples/lens_ensemble.py",
    *(
        f"docs/benchmarks/development297/{k}"
        for k in ("METHOD.md", "study.py", "worker.py", "driver.py", "measure.sh")
    ),
)
SOURCES = tuple(
    dict.fromkeys(
        (*STATIC, *previous.SOURCES, "src/rastropy/_lens_ensembles.py", "rust/src/lens_ensemble.rs")
    )
)


def manifest():
    return {k: sha(ROOT / k) for k in SOURCES}


def schedule():
    # Two squares plus reversed rows balance positions and directed carryover.
    rows = []
    for k in range(5):
        row = [ARMS[(k + i) % 5] for i in (0, 1, 4, 2, 3)]
        rows.extend((row, row[::-1]))
    random.Random(2972026).shuffle(rows)
    return [list(ARMS), *rows]


def check(task, arm, row, seen, gate, binary):
    book = task == "notebook"
    require(row["arm"] == arm and row["task"] == task and row["gate"] is gate, "visit")
    require(row["native"] == (binary if arm in ROUTED else None), "binary")
    require(row["versions"] == seen["versions"] and row["input"] == CASES[task][2], "inputs")
    require(row["result"] == seen["result"] and not row["result"]["warnings"], "observations")
    require(row["restored"] is True, "bindings")
    require(row["trace"] == (seen["trace"] if gate else {}), "numerical trace")
    require(
        all(type(row[k]) is int and row[k] > 0 for k in ("cpu", "wall", "rss")), "resource counters"
    )
    phases = row["phases"]
    require(
        len(phases) == (3 if book else 2)
        and all(type(v) is int and v > 0 for v in phases)
        and sum(phases) == row["wall"],
        "phase clocks",
    )
    if gate:
        count = 17939 if book else 32
        require(row["trace"]["grids"]["count"] == count, "grids")
        require(row["trace"]["terms"]["count"] == (3 if book else 1) * count, "lens terms")
        require(row["trace"]["moves"]["count"] == (200 if book else 0), "moves")
    if arm in BATCH:
        expected = {
            "emcee.EnsembleSampler.compute_log_prob:rust:flat lens ensemble": 401 if book else 1
        }
        require(
            row["calls"] == (expected if gate else {}) and row["grid"] is None, "batch dispatch"
        )
    elif arm == "previous":
        count = 17939 if book else 32
        require(row["grid"] == dict(hits=count, fallbacks=0, restored=True), "grid count")
        calls = row["calls"]
        if gate:
            require(
                calls.get("hierarc.LensLikelihood.lens_log_likelihood:rust:flat distance grid")
                == (53817 if book else 32),
                "previous predictions",
            )
            require(
                calls.get("lenstronomy.KDELikelihood.logLikelihood:rust:prepare")
                == (3 if book else 1)
                and calls.get("lenstronomy.KDELikelihood.logLikelihood:rust:reuse")
                == (53814 if book else 31),
                "previous KDE",
            )
        else:
            require(not calls, "timed instrumentation")
    else:
        require(row["calls"] == {} and row["grid"] is None, "stock dispatch")


if __name__ == "__main__":
    import sys

    name, file, expected, _ = CASES[sys.argv[1]]
    print(LENS if name is None else CHAINS + file, file, expected)
