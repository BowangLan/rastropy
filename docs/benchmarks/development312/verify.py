"""Offline verification for the three solar line jobs and their paired comparisons."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import permutations
from statistics import median

import numpy as np
from analysis import PAIRS, analyze, decision
from run import (
    ARMS,
    ATLAS,
    FILES,
    HERE,
    PREPARED,
    SEED,
    TIERS,
    canonical,
    schedule,
    validate,
)
from work import CASES

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha

BUILDS = {
    "initial": ("f224e23168f182c4a72ea8a1e2b8f8c526bb058c", 50203358860),
    "revised": ("5170f5c4183bae4cb86036c290a264d4437658ec", 50204191621),
}


def git_sha(path, rev):
    return hashlib.sha256(
        subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
    ).hexdigest()


def audit(data, tier, sources, rev):
    plan = data["plan"]
    machine = plan["host"]
    require(
        plan["tier"] == tier
        and plan["seed"] == SEED
        and plan["sources"] == sources
        and plan["prepared"] == PREPARED
        and plan["atlas"] == ATLAS,
        "measurement plan",
    )
    require(
        machine["environment"] == ENV
        and machine["revision"] == rev
        and machine["python"] == "3.12.16"
        and machine["model"]
        and "x86_64" in machine["platform"]
        and "Linux" in machine["platform"]
        and len(machine["cpus"]) == 1
        and machine["cpus"][0] >= 0
        and machine["schedule"] == sources["docs/benchmarks/development275/schedule.py"],
        "measurement host",
    )
    for key in ("binary", "wheel"):
        require(re.fullmatch("[0-9a-f]{64}", plan[key]), "build")
    visits = data["rounds"]
    require(len(visits) == 13, "round count")
    baseline = visits[0]["entries"]["stock"]
    for c in CASES:
        require(re.fullmatch("[0-9a-f]{64}", baseline["tasks"][c]["digest"]), "observations")
    for i, (order, group) in enumerate(zip(schedule(), visits, strict=True)):
        require(
            group["index"] == i and group["order"] == order and set(group["entries"]) == set(ARMS),
            "order",
        )
        for arm in ARMS:
            validate(group["entries"][arm], arm, plan, i == 0, baseline)
    require(
        Counter(tuple(g["order"]) for g in visits[1:]) == dict.fromkeys(permutations(ARMS), 2),
        "balance",
    )


def statistics(data):
    """Independent order-statistic implementation of the planned bootstrap."""
    groups = [r["entries"] for r in data["rounds"][1:]]
    estimates = analyze(data)
    draw = np.random.default_rng(SEED).integers(0, 12, size=(10000, 12))
    for case in CASES:
        tables = {a: [g[a]["tasks"][case] for g in groups] for a in ARMS}
        row = estimates[case]
        for a, records in tables.items():
            n = records[0]["count"]
            require(median(r["wall"] for r in records) / n / 1e6 == row["ms"][a], "wall median")
            require(median(r["cpu"] for r in records) / n / 1e6 == row["cpu"][a], "cpu median")
        for (a, b), name in zip(PAIRS, ("speed", "repeat"), strict=True):
            ratios = [x["wall"] / y["wall"] for x, y in zip(tables[a], tables[b], strict=True)]
            rows = np.sort(np.asarray(ratios)[draw], axis=1)
            ordered = np.sort((rows[:, 5] + rows[:, 6]) / 2)
            # Linear interpolation at ranks 249.975 and 9749.025.
            exact = [
                median(ratios),
                ordered[249] * 0.025 + ordered[250] * 0.975,
                ordered[9749] * 0.975 + ordered[9750] * 0.025,
            ]
            require(np.allclose(row[name], exact, rtol=1e-12, atol=0), "median and interval")


def negatives(data, tier, sources, rev):
    start = "rounds.3.entries.current."
    changes = {
        "plan.seed": 0,
        "plan.tier": "bad",
        "plan.sources": {},
        "plan.prepared": "bad",
        "plan.atlas": "bad",
        "plan.host.revision": "bad",
        "plan.host.cpus": [0, 1],
        "plan.host.environment": {},
        "plan.wheel": "bad",
        "rounds.1.index": 0,
        "rounds.4.order": [],
        "rounds.0.entries.current.tasks.fit.route.calls": {},
        "rounds.7.entries.control.binary": "unexpected",
        "rounds.8.entries.stock.gate": True,
        start + "packages": {},
        start + "input": "bad",
        start + "peak_kib": 0,
        start + "binary": "bad",
        start + "tasks.fit.digest": "bad",
        start + "tasks.fit.solver.windows": 0,
        start + "tasks.fit.solver.successes": 0,
        start + "tasks.fit.warnings": -1,
        start + "tasks.fit.route.fallbacks": 1,
        start + "tasks.broad.wall": -1,
        start + "tasks.profile.count": 0,
        start + "tasks.jacobian.cpu": 0,
        start + "tasks.jacobian.route.derivatives": 0,
    }
    for key, new in changes.items():
        damaged = deepcopy(data)
        *parts, last = key.split(".")
        obj = damaged
        for p in parts:
            obj = obj[int(p) if p.isdigit() else p]
        require(obj[last] != new, "ineffective mutation")
        obj[last] = new
        try:
            audit(damaged, tier, sources, rev)
        except ValueError:
            continue
        raise ValueError("missed mutation " + key)
    for repeat in ((1, 0.949, 1.04), (1, 0.96, 1.051)):
        require(decision((201, 199, 202), repeat) == "Unstable repeat", "unstable veto")
    return len(changes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    manifests = []
    for kind, (rev, run) in BUILDS.items():
        folder = HERE / "initial" if kind == "initial" else HERE
        pins = json.loads((folder / "pins.json").read_bytes())
        sources = pins["sources"]
        require(
            pins["revision"] == rev and pins["run"] == run and set(sources) == set(FILES), "archive"
        )
        manifests.append(sources)
        for path, h in sources.items():
            if path.startswith(("benchmarks/", "docs/")):
                require(sha(ROOT / path) == h, "observer drift " + path)
            if args.git:
                require(git_sha(path, rev) == h, "source at measured revision " + path)
        for t in TIERS:
            path = folder / (t + ".json")
            require(sha(path) == pins["records"][path.name], "checksum " + t)
            raw = path.read_bytes()
            data = json.loads(raw)
            require(canonical(data) == raw, "record encoding")
            audit(data, t, sources, rev)
            statistics(data)
            n = negatives(data, t, sources, rev)
            print(f"{kind} {t} verified 39 workers, 156 timings and {n} rejection checks")
    a, b = manifests
    require({p for p in a if a[p] != b[p]} == {"rust/src/gaussian_line.rs"}, "unexpected changes")
    for file in ("limits.json", "upstream.json"):
        require(sha(HERE / file) == pins["records"][file], "local checksum " + file)


if __name__ == "__main__":
    main()
