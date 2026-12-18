"""Verify M17 identities, paired comparisons and dispatch from a full or shallow checkout."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import pairwise, permutations
from math import isclose
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require
from docs.benchmarks.development352.analysis import TIERS, analyze
from docs.benchmarks.development352.run import (
    ARMS,
    FILES,
    HERE,
    PRIOR,
    SEED,
    canonical,
    expected,
    schedule,
    sha,
    validate,
)

REV = "9583f7c22e246ae8dd00389f7ccc50e39abcf5b2"
RUN = 50391059060
MODULES = {"wrapper": "src/rastropy/wcs/_mapping.py", "sampler": "src/rastropy/wcs/_sample.py"}


def gitsha(revision, name):
    return hashlib.sha256(
        subprocess.check_output(["git", "show", revision + ":" + name], cwd=ROOT)
    ).hexdigest()


def audit(doc, tier, sources):
    plan = doc["plan"]
    host = plan["host"]
    require(
        plan["tier"] == tier
        and plan["baseline_parent"] == PRIOR
        and plan["run"] == str(RUN)
        and plan["seed"] == SEED
        and plan["digest"] == expected(tier)
        and plan["sources"] == sources,
        "input or source",
    )
    require(
        host["revision"] == REV
        and host["python"] == "3.12.16"
        and host["environment"] == ENV
        and "Linux" in host["platform"]
        and "x86_64" in host["platform"]
        and host["model"]
        and len(host["cpus"]) == 1
        and host["cpus"][0] >= 0
        and host["schedule"] == sources["docs/benchmarks/development275/schedule.py"],
        "host",
    )
    builds = plan["builds"]
    require(set(builds) == set(ARMS[2:]) and builds["current"] == builds["previous"], "previous")
    for key, name in MODULES.items():
        require(builds["current"][key] == sources[name], "wrong wrapper")
    for key in ("binary", "wheel"):
        values = {b[key] for b in builds.values()}
        require(
            len(values) == 1 and all(re.fullmatch("[0-9a-f]{64}", v) for v in values),
            "wrong binary",
        )
    groups = doc["rounds"]
    require(len(groups) == len(schedule()) == 9, "rounds")
    for i, (group, order) in enumerate(zip(groups, schedule(), strict=True)):
        entries = group["entries"]
        require(
            group["order"] == order and set(entries) == set(order) and group["index"] == i, "order"
        )
        require(
            entries["current"]["status"] == groups[0]["entries"]["current"]["status"], "pixel count"
        )
        for arm in ARMS:
            validate(entries[arm], arm, i == 0, plan)
        require(
            entries["current"]["clocks"]["route"] == entries["previous"]["clocks"]["route"],
            "changed cache behavior",
        )
    for pos in range(4):
        require(Counter(g["order"][pos] for g in groups[1:]) == dict.fromkeys(ARMS, 2), "positions")
    pairs = Counter(p for g in groups[1:] for p in pairwise(g["order"]))
    require(pairs == dict.fromkeys(permutations(ARMS, 2), 2), "transitions")


def negatives(doc, tier, sources):
    base = "rounds.4.entries.current."
    mutations = {
        "plan.tier": "bad",
        "plan.host.revision": "bad",
        "plan.host.cpus": [0, 1],
        "plan.host.environment": {},
        "plan.baseline_parent": "bad",
        "plan.run": "bad",
        base + "status.bounded": 0,
        "rounds.3.entries.previous.status.bounded": 500000,
        base + "status.bound": False,
        "plan.sources": {},
        "plan.digest": "bad",
        "plan.builds.current.sampler": "bad",
        "plan.builds.previous.wheel": "bad",
        "rounds.3.order": list(ARMS) * 2,
        "rounds.2.index": 4,
        "rounds.0.entries.current.calls": [],
        "rounds.0.entries.stock.binary": "unexpected",
        "rounds.7.entries.previous.status.fused": 0,
        "rounds.8.entries.control.restored": False,
        base + "digest": "bad",
        base + "binary": "bad",
        base + "status.fused": 0,
        base + "packages": {},
        base + "clocks.wall": 0,
        base + "clocks.cpu": -1,
        base + "clocks.rss_kib": 0,
        base + "clocks.stages": [1],
        base + "clocks.route.sampled": 0,
        base + "clocks.route.retained_bytes": 1,
        base + "clocks.route.hits": 0,
        base + "clocks.route.parallel": 1,
    }
    for path, value in mutations.items():
        sample = deepcopy(doc)
        container = sample
        *parts, key = path.split(".")
        for part in parts:
            container = container[int(part) if part.isdecimal() else part]
        require(container[key] != value, "mutation is ineffective")
        container[key] = value
        try:
            audit(sample, tier, sources)
        except ValueError:
            continue
        raise ValueError("undetected change to " + path)

    # Deliberately skew the repeat so the decisions must be suppressed.
    changed = deepcopy(doc)
    for g in changed["rounds"][1:]:
        clock = g["entries"]["control"]["clocks"]
        clock["wall"] *= 3
        clock["stages"][-1] *= 3
        clock["stages"][0] *= 3
    trial = analyze(changed)
    for field in ("wall", "first", "final"):
        require(trial[field]["decisions"] == ["Unstable repeat"] * 2, "repeat suppression")
    return len(mutations)


def check_statistics(doc):
    measured = doc["rounds"][1:]
    summary = analyze(doc)
    draws = np.random.default_rng(3112026).integers(8, size=(10000, 8)).tolist()

    # Independently reconstruct percentiles by sorting Python medians and
    # interpolating at the two fractional ranks. No np.percentile here.
    def sampled(values):
        estimates = sorted(median(values[j] for j in sample) for sample in draws)

        def q(k):
            i, remainder = divmod(k * (len(estimates) - 1), 40)
            return estimates[i] + (estimates[i + 1] - estimates[i]) * remainder / 40

        return median(values), q(1), q(39)

    for field in ("wall", "first", "final"):

        def read(g, arm):
            c = g["entries"][arm]["clocks"]
            return c["wall"] if field == "wall" else c["stages"][0 if field == "first" else -1]

        for arm in ARMS:
            ref = median(read(g, arm) for g in measured) / 1e9
            require(ref == summary[field]["seconds"][arm], "median time")
        comparisons = (("stock", "control"), ("stock", "current"), ("previous", "current"))
        for (a, b), (point, lo, hi), exact in zip(
            comparisons, summary[field]["ratios"], summary[field]["exact"], strict=True
        ):
            raw = median(read(g, a) / read(g, b) for g in measured)
            require(raw == point and lo <= raw <= hi, "paired ratio")
            truth = sampled([read(g, a) / read(g, b) for g in measured])
            for actual, target in zip((point, lo, hi), truth, strict=True):
                require(isclose(actual, target, rel_tol=1e-13), "prespecified bootstrap")
            ratios = sorted(Fraction(read(g, a), read(g, b)) for g in measured)
            require(
                float(median(ratios)) == exact[0] and exact[1] <= exact[0] <= exact[2],
                "exact median",
            )
            # The complete distribution has support on pairs of middle ranks.
            support = {float((i + j) / 2) for i in ratios for j in ratios}
            require(set(exact) <= support, "exact quantile support")


def check_local(pins):
    from docs.benchmarks.development291.observe import reference

    require(
        set(pins["checks"])
        == {
            "upstream.json",
            "suite.json",
            "full-grid.json",
            "boundary.json",
            "audit.py",
            "boundary.py",
            "upstream.py",
        },
        "local checks",
    )
    for name, digest in pins["checks"].items():
        require(sha(HERE / name) == digest, name)
    audit = json.loads((HERE / "full-grid.json").read_bytes())
    require(audit["shape"] == [2201, 1800] and not audit["warnings"], "grid")
    require(audit["observer"] == sha(HERE / "audit.py"), "observer")
    require(len(audit["rows"]) == 8 and re.fullmatch("[a-f0-9]{64}", audit["native"]), "local core")
    for row, digest in zip(audit["rows"], reference("super")["detectors"], strict=True):
        require(row["positions"] == 2201 * 1800 and row["forward"] == digest, "full grid")
        require(re.fullmatch("[a-f0-9]{64}", row["inverse"]), "reverse")
        require(
            len(row["max_abs_error"]) == 2 and all(0 <= x < 1e-8 for x in row["max_abs_error"]),
            "residual",
        )
    for row, side in zip(
        json.loads((HERE / "boundary.json").read_bytes()), (512, 4096), strict=True
    ):
        require(
            row["shape"] == [side] * 2 and row["bounded"] == row["positions"] == side**2, "limit"
        )
        require(
            0 < row["finite"] <= side**2 and 0 < row["peak_retained_bytes"] <= 2**30, "footprint"
        )
        require(
            all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in ("output", "coverage", "source")),
            "pixels",
        )
    scoped = json.loads((HERE / "upstream.json").read_bytes())
    stock = json.loads((HERE / "suite.json").read_bytes())
    counts = scoped.pop("scope")
    require(
        scoped == stock
        and stock["exit_code"] == 0
        and stock["cases"] == 673
        and stock["notices"] == 25
        and len(stock["files"]) == 6
        and stock["counts"] == {"passed": 532, "failed": 0, "skipped": 141},
        "upstream",
    )
    require(
        counts["restored"] is True
        and counts["retained_bytes"] == 0
        and counts["bounded"] == counts["projected"] == counts["grid_samples"] == 0
        and counts["sampled"] == 408
        and counts["fallbacks"] == 3514,
        "scope",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REV and pins["run"] == RUN, "archive identity")
    check_local(pins)
    sources = pins["sources"]
    require(set(sources) == set(FILES), "manifest")
    for file, checksum in sources.items():
        if file.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / file) == checksum, "driver drift " + file)
        if args.git:
            require(gitsha(REV, file) == checksum, "historical source " + file)
    for t in TIERS:
        path = HERE / (t + ".json")
        require(sha(path) == pins["records"][t], "record hash")
        doc = json.loads(path.read_bytes())
        require(canonical(doc) + b"\n" == path.read_bytes(), "noncanonical bytes")
        audit(doc, t, sources)
        check_statistics(doc)
        count = negatives(doc, t, sources)
        print(f"{t} verified 36 processes and {count} deliberately damaged records")


if __name__ == "__main__":
    main()
