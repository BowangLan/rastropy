"""Frozen workload, balanced solver visits and requirements for a complete result."""

import json
import random
import re
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.gaussian_pruning import challenge
from docs.benchmarks.infrared_cadence import study as calendar
from docs.benchmarks.long_curve import worker as public

HERE = Path(__file__).resolve().parent
METHOD = "c02470d9b131635daba7b78ad940c6b20a14e05f55ebcf7c306924210a062b25"
TIMING = "a6612045fa2946d3a58cc6eddf5eaef86202427ec000fa2af3814bc4fa00f40e"
PRIMARY = ("astropy", "direct", "scope")
ARMS = (*PRIMARY, *(a + "_repeat" for a in PRIMARY))
CHECKS = (*PRIMARY, "plain")
CLOCKS = ("cpu", "wall")
STAGES = ("fit", "review", "write")
SEED = 8142026
HEX = re.compile("[0-9a-f]{64}")
UPDATES = 5583 + 3406
FILES = (
    "examples/wise_history.py",
    "examples/wise_followup.py",
    ".github/workflows/wise-history.yml",
    "docs/benchmarks/infrared_alerts/search.py",
    *(name for name in calendar.FILES if not name.startswith(".github/")),
    *(f"docs/releases/{calendar.TAG}/{f}" for f in ("SHA256SUMS", "timeseries.txt", "builds.json")),
    *(
        f"docs/benchmarks/wise_history/{name}"
        for name in (
            "METHOD.md",
            "TIMING.md",
            "measure.sh",
            "study.py",
            "audit.py",
            "run.py",
            "worker.py",
        )
    ),
)


def sources():
    require(len(FILES) == len(set(FILES)), "source inventory")
    require(sha(HERE / "METHOD.md") == METHOD and sha(HERE / "TIMING.md") == TIMING, "design")
    return {p: sha(ROOT / p) for p in FILES}


def schedule(practice):
    plan = [[-1, arm] for arm in CHECKS]
    if practice:
        return plan
    plan.extend([0, a] for a in ARMS)
    gen = random.Random(SEED)
    labels = list(ARMS)
    for block in range(2):
        gen.shuffle(labels)
        rows = [[labels[(i + j) % 6] for j in (0, 1, -1, 2, -2, 3)] for i in range(6)]
        gen.shuffle(rows)
        plan.extend([6 * block + i + 1, arm] for i, row in enumerate(rows) for arm in row)
    return plan


def check_head(h):
    require(type(h["practice"]) is bool and h["plan"] == schedule(h["practice"]), "study order")
    require(HEX.fullmatch(h["input"]), "input digest")
    require(
        set(h["sources"]) == set(FILES) and all(HEX.fullmatch(x) for x in h["sources"].values()),
        "code",
    )
    host, runtime, package = h["host"], h["runtime"], h["package"]
    require(host["environment"] == ENV and runtime["settings"] == public.VARIABLES, "environment")
    require(len(host["cpus"]) == 1 and host["cpus"] == runtime["cpus"], "one CPU")
    require(all(host[k] == runtime[k] for k in ("model", "platform")), "same machine")
    require(
        runtime["versions"] == ["3.12.16", "7.2.4", "2.5.5"]
        and runtime["files"] == challenge.FILES,
        "stack",
    )
    require(
        host["python"] == "3.12.16"
        and host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"),
        "host",
    )
    meta = json.loads((calendar.RELEASE / "builds.json").read_bytes())
    require(meta["revision"] == calendar.SOURCE and meta["tag"] == calendar.TAG, "public version")
    (entry,) = (r for r in meta["wheels"] if r["name"] == public.BINARY)
    require(
        package["wheel"] == entry["sha"] and package["native"] == entry["native"], "installed wheel"
    )
    b = package["build"]
    require(
        b["target"] == "x86_64-unknown-linux-gnu"
        and b["profile"] == "release"
        and b["opt_level"] == "3"
        and not b["fast_math"]
        and not b["debug_assertions"]
        and package["installed"] == 176,
        "release settings",
    )


def validate(head, item, index, seen, reference):
    mark, arm = head["plan"][index]
    rust = arm.removesuffix("_repeat") in ("direct", "scope")
    require(item["round"] == mark and item["arm"] == arm, "worker order")
    require(item["host"] == head["host"] and item["runtime"] == head["runtime"], "runtime")
    require(item["package"] == (head["package"] if rust else None), "installed solver")
    require(item["input"] == head["input"] and item["warnings"] == [], "state")
    pid = item["pid"]
    require(type(pid) is int and pid > 0 and pid not in seen, "new process")
    seen.add(pid)
    r = item["result"]
    require(
        set(r) == {"edges", "bases", "events", "csv", "updates", "boundaries", "alerts", "sources"},
        "result fields",
    )
    require(all(HEX.fullmatch(r[k]) for k in ("edges", "bases", "events", "csv")), "digests")
    require(
        all(type(r[k]) is int for k in ("updates", "boundaries", "alerts", "sources")), "counts"
    )
    n = r["updates"]
    require(n > 0 and (head["practice"] or n == UPDATES), "all eligible updates")
    require(r["boundaries"] >= 4 * n and 0 <= r["sources"] <= r["alerts"] <= n, "decisions")
    if index == 0:
        require(not reference and arm == "astropy" and mark == -1, "independent reference")
        reference.update(result=r, calls=item["prefixes"])
    if arm != "plain":
        require(canonical(r) == canonical(reference["result"]), "answer or state changed")
    else:
        require(r["boundaries"] == 4 * n and mark == -1, "single block")
    base = {"arm", "round", "host", "runtime", "package", "input", "warnings", "pid", "result"}
    if mark < 0:
        require(set(item) == base | {"dispatch", "prefixes", "archive"}, "untimed worker")
        trace = [["stats.bayesian_blocks", "rust", "measures", 2 * n]] if rust else []
        require(item["dispatch"] == trace, "all routes")
        if arm == "plain":
            require(item["prefixes"] is None, "no solver")
        else:
            require(
                HEX.fullmatch(item["prefixes"]) and item["prefixes"] == reference["calls"],
                "prefix data",
            )
        require(
            HEX.fullmatch(item["archive"]) if index == 0 else item["archive"] is None,
            "edge archive",
        )
        return
    require(set(item) == base | {"timings", "kib"}, "timed worker")
    require(type(item["kib"]) is int and item["kib"] > 0, "resident memory")
    values = item["timings"]
    require(
        set(values) == {a + c for a in ("", *(v + "_" for v in STAGES)) for c in CLOCKS},
        "timed stages",
    )
    require(all(type(v) is int and v > 0 for v in values.values()), "positive times")
    for clock in CLOCKS:
        require(values[clock] == sum(values[v + "_" + clock] for v in STAGES), "stage sum")
