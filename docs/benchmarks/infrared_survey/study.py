"""Freeze the six-process schedule, pairing, input and output checks."""

import random
import re
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import archive, normalize, signals
from docs.benchmarks.infrared_survey.archive import HERE

ARM = dict(
    stock="stock", control="stock", rust="direct", repeat="direct", scope="scope", context="scope"
)
PAIRS = dict(
    direct=("stock", "control", "rust", "repeat"), scope=("stock", "control", "scope", "context")
)
CLOCKS = ("wall", "cpu", "fit_wall", "fit_cpu")
TIMINGS = tuple(
    prefix + c for prefix in ("", "prepare_", "fit_", "finish_") for c in ("wall", "cpu")
)
FILES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    ".github/workflows/infrared-survey.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/record_checks.py",
    "examples/neowise_blocks.py",
    "examples/infrared_search.py",
    *(
        f"docs/benchmarks/infrared_survey/{name}"
        for name in (
            "METHOD.md",
            "archive.py",
            "normalize.py",
            "convert.py",
            "check.py",
            "signals.py",
            "sources.txt",
            "study.py",
            "worker.py",
            "run.py",
            "measure.sh",
            normalize.LABELS,
            normalize.SAMPLE,
            normalize.SUMMARY,
        )
    ),
)
ROUNDS = 36


def sources():
    names = (HERE / "sources.txt").read_text().splitlines()
    require(names == sorted(set(names)), "sources")
    identities = {k: sha(ROOT / k) for k in (*FILES, *names)}
    return dict(files=len(identities), combined=digest(canonical(identities)))


def schedule(smoke=False):
    """A Williams design counterbalances order and adjacent carry-over within each six rounds."""
    if smoke:
        return [list(ARM), list(reversed(ARM))]
    rng = random.Random(signals.SEED)
    arms = list(ARM)
    result = [arms.copy()]
    for _ in range(ROUNDS // 6):
        rng.shuffle(arms)
        square = [[arms[(i + j) % 6] for j in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(square)
        for col in zip(*square, strict=True):
            require(Counter(col) == Counter(list(ARM)), "positions")
        require(
            Counter(x for row in square for x in pairwise(row)) == Counter(permutations(ARM, 2)),
            "neighbors",
        )
        result.extend(square)
    return result


def check_round(row, i, order, high, outcome):
    require(row["order"] == order and row["index"] == i and row["warmup"] is (i == 0), "round")
    require(set(row["values"]) == set(ARM), "arms")
    for k, entry in row["values"].items():
        require(entry["digest"] == digest(canonical(outcome)), "different outcome")
        require(entry["rust"] == (0 if ARM[k] == "stock" else outcome["fits"]), "dispatch")
        require(
            type(entry["kib"]) is int and entry["kib"] >= high[k] > -1 and entry["kib"] > 0, "RSS"
        )
        high[k] = entry["kib"]
        times = entry["timings"]
        require(
            set(times) == set(TIMINGS) and all(type(x) is int and x > 0 for x in times.values()),
            "clocks",
        )
        for c in ("wall", "cpu"):
            require(
                times[c] == sum(times[p + c] for p in ("prepare_", "fit_", "finish_")),
                "nested clocks",
            )


def check_outcome(x, inputs):
    require(x["fits"] == inputs["fits"] and x["fits"] > 0, "fits")
    boundaries, splits = x["counts"]
    require(
        0 <= splits <= x["fits"]
        and 2 * x["fits"] + splits <= boundaries <= 2 * inputs["sizes"][-1],
        "edge count",
    )
    for k in ("file", "samples", "edges", "decisions", "predictions"):
        require(re.fullmatch("[0-9a-f]{64}", x[k]), "digest")


def check_workers(doc):
    h = doc["host"]
    require(h["environment"] == ENV and h["python"] == "3.12.16" and len(h["cpus"]) == 1, "runtime")
    require(h["platform"].startswith("Linux-") and h["model"] and "x86_64" in h["platform"], "host")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "host pin")
    require(set(doc["binaries"]) == {"wheel", "native"}, "wheel and extension")
    group = doc["workers"]
    require(set(group) == set(ARM) and len({g["pid"] for g in group.values()}) == 6, "six workers")
    reference = group["stock"]["reference"]
    require(
        set(reference)
        == {"astropy.stats.bayesian_blocks", "numpy._core._multiarray_umath", "astropy.io.fits"},
        "modules",
    )
    for value in (*reference.values(), *doc["binaries"].values()):
        require(re.fullmatch("[a-f0-9]{64}", value), "module hash")
    for arm, engine in ARM.items():
        g = group[arm]
        require(g["host"] == h and g["mode"] == engine and g["reference"] == reference, "worker")
        require(
            g["inputs"] == digest(canonical(doc["inputs"]))
            and g["versions"] == ["3.12.16", "7.2.4", "2.5.5"],
            "input or stack",
        )
        if engine == "stock":
            require(g["build"] is g["native"] is None, "stock")
        else:
            require(g["native"] == doc["binaries"]["native"], "native")
            build = g["build"]
            require(build == group["rust"]["build"] and build["profile"] == "release", "release")
            require(not build["fast_math"] and not build["debug_assertions"], "flags")
            require(build["opt_level"] == "3" and build["kernel_threads"] == 1, "optimization")


def verify(doc, labels):
    require(doc["complete"] is True and type(doc["smoke"]) is bool, "status")
    check_workers(doc)
    inputs = doc["inputs"]
    require(
        [int(t["ParentSamp"]) for t in labels] == inputs["parents"]
        and len(labels) == archive.TOTAL,
        "IDs",
    )
    require(
        len(inputs["lengths"]) == len(labels) and sum(inputs["lengths"]) == inputs["sizes"][-1],
        "visits",
    )
    require(inputs["fits"] == 2 * sum(n >= 2 for n in inputs["lengths"]), "expected fits")
    require(
        len(inputs["sizes"]) == 7 and inputs["sizes"] == sorted(inputs["sizes"], reverse=True),
        "inputs",
    )
    high = dict.fromkeys(ARM, 0)
    for i, (r, order) in enumerate(zip(doc["rounds"], schedule(doc["smoke"]), strict=True)):
        check_round(r, i, order, high, doc["observed"])
    check_outcome(doc["observed"], inputs)
    choices = doc["choices"]
    require([row[1] for row in choices] == inputs["lengths"], "retained visits")
    observed = signals.classify(signals.predictions(choices), labels)
    require(doc["observed"]["predictions"] == digest(canonical(choices)), "predictions")
    require(doc["observed"]["samples"] == inputs["visits"], "prepared inputs")
    scores = doc["scores"]
    require(
        scores["observed"] == signals.totals(observed)
        and scores["visits"] == signals.strata(observed),
        "observed counts",
    )
    n = 1 if doc["smoke"] else signals.TRIALS
    trials, hosts = scores["trials"], scores["by_host"]
    require(len(doc["shuffled"]) == len(trials) == n and len(hosts) == len(labels), "controls")
    for i, row in enumerate(doc["shuffled"], 1):
        require(row["index"] == i and set(row["arms"]) == {"stock", "rust"}, "shuffle")
        check_outcome(row["outcome"], inputs)
        for k in ("stock", "rust"):
            entry = row["arms"][k]
            require(entry["digest"] == digest(canonical(row["outcome"])), "control digest")
            require(entry["rust"] == (inputs["fits"] if k == "rust" else 0), "control route")
    require(
        len({r["outcome"]["samples"] for r in doc["shuffled"]} | {inputs["visits"]}) == n + 1,
        "unique trials",
    )
    for k in signals.METRICS:
        require(sum(t[k] for t in trials) == sum(h[k] for h in hosts), "marginals")
    for t in trials:
        require(
            t["n"] == len(labels) and t["passing"] == scores["observed"]["passing"], "trial size"
        )
    for v, h in zip(observed, hosts, strict=True):
        require(h["n"] == n and h["passing"] == n * v["passing"], "host size")
    for a in (*trials, *hosts):
        require(all(0 <= a[k] <= a["n"] for k in signals.METRICS), "control counts")
        require(
            a["both"]
            <= min(a["overlap"], a["matched"])
            <= max(a["overlap"], a["matched"])
            <= a["candidates"],
            "matches",
        )
        require(
            a["passing_match"] <= a["passing_candidate"] <= min(a["passing"], a["candidates"]),
            "passing",
        )
        require(a["passing_match"] <= a["matched"], "matched cut")
