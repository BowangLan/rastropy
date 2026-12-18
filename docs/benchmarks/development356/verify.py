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

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require
from docs.benchmarks.development356 import method
from docs.benchmarks.development356.analysis import TIERS
from docs.benchmarks.development356.analysis import summarize as analyze
from docs.benchmarks.development356.run import (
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

REV = "184191847acbbd9738496f0a87dc6f6a4cd30b4a"
RUN = 50409873844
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
            digest = entries[arm]["render"]["digest"]
            require(
                re.fullmatch("[a-f0-9]{64}", digest)
                and digest == groups[0]["entries"]["stock"]["render"]["digest"],
                "RGBA bytes",
            )
            if arm in ARMS[2:]:
                require(
                    entries[arm]["status"]["bounded"]
                    == groups[0]["entries"]["current"]["status"]["bounded"],
                    "different bound count",
                )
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
        base + "render.wall": 0,
        base + "render.peak": 0,
        base + "render.digest": "bad",
        base + "render.saves": {"png": -1},
        base + "status.rendering": False,
        "rounds.0.entries.current.render.calls": [],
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
        extra = g["entries"]["control"]["render"]
        extra["wall"] *= 3
        for fmt in extra["saves"]:
            extra["saves"][fmt] *= 3
        clock["wall"] *= 3
        clock["stages"][-1] *= 3
        clock["stages"][0] *= 3
    trial = analyze(changed)
    for field in fields(doc):
        require(trial[field]["decisions"] == ["Unstable repeat"] * 2, "repeat suppression")
    return len(mutations)


def fields(doc):
    return ("wall", "first", "final", "color") + (
        ("exports",) if doc["plan"]["tier"] == "super" else ()
    )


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

    for field in fields(doc):

        def read(g, arm):
            if field == "exports":
                return sum(g["entries"][arm]["render"]["saves"].values())
            if field == "color":
                return g["entries"][arm]["render"]["wall"]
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


WARM_REV = "ccb1de5970d155c93199ff2fd2ac62624b73bb71"
WARM_RUN = 50410652504


def audit_warm(doc, tier, first, sources):
    plan = doc["plan"]
    host = plan["host"]
    require(
        plan["tier"] == tier
        and plan["run"] == str(WARM_RUN)
        and host["revision"] == WARM_REV
        and host["environment"] == ENV
        and host["python"] == "3.12.16"
        and host["model"]
        and len(host["cpus"]) == 1
        and "Linux" in host["platform"]
        and "x86_64" in host["platform"]
        and plan["sources"] == sources
        and host["schedule"] == sources["docs/benchmarks/development275/schedule.py"],
        "warm host",
    )
    build = plan["builds"]["current"]
    require(
        plan["builds"]["previous"] == build
        and all(re.fullmatch("[a-f0-9]{64}", v) for v in build.values())
        and build["sampler"] == sources[MODULES["sampler"]]
        and build["wrapper"] == sources[MODULES["wrapper"]]
        and set(build) == {"binary", "wheel", "sampler", "wrapper"},
        "warm wheel",
    )
    groups = doc["rounds"]
    expected = [list(ARMS), *orders(ARMS, 6)]
    require(len(groups) == 25, "warm sample")
    digest = first["rounds"][0]["entries"]["stock"]["render"]["digest"]
    for i, (group, sequence) in enumerate(zip(groups, expected, strict=True)):
        require(
            group["index"] == i
            and group["order"] == sequence
            and set(group["entries"]) == set(ARMS),
            "warm order",
        )
        for arm, row in group["entries"].items():
            func = "matplotlib.Colorizer.to_rgba" if arm == "current" else "matplotlib.Colormap"
            trace = [[func, "rust", "float", 4]] if not i and arm in ARMS[2:] else []
            require(
                row["arm"] == arm
                and row["calls"] == trace
                and row["digest"] == digest
                and row["cpus"] == host["cpus"]
                and type(row["rss"]) is int
                and row["rss"] > 0,
                "warm dispatch or result",
            )
            pairs = row["clocks"]
            require(
                len(pairs) == 4
                and all(
                    len(pair) == 2 and all(type(n) is int and n > 0 for n in pair) for pair in pairs
                ),
                "warm times",
            )
    stats = method.summarize(doc)
    draws = np.random.default_rng(3112026).integers(24, size=(10000, 24)).tolist()
    for j, arm in enumerate(("control", "current", "current")):

        def clock(group, which):
            return sum(p[0] for p in group["entries"][which]["clocks"])

        ratios = [clock(g, "stock" if j < 2 else "previous") / clock(g, arm) for g in groups[1:]]
        distribution = sorted(median(ratios[k] for k in draw) for draw in draws)
        low = distribution[249] * 0.025 + distribution[250] * 0.975
        high = distribution[9749] * 0.975 + distribution[9750] * 0.025
        for a, b in zip((median(ratios), low, high), stats["ratios"][j], strict=True):
            require(isclose(a, b, rel_tol=1e-13), "warm interval")


def warm(tier, first, pins):
    path = HERE / f"warm-{tier}.json"
    doc = method.load(tier)
    require(
        path.read_bytes() == canonical(doc) + b"\n" and sha(path) == pins["warm_records"][tier],
        "warm log",
    )
    sources = pins["warm_sources"]
    audit_warm(doc, tier, first, sources)
    for key, value in (
        ("clocks", []),
        ("digest", "bad"),
        ("calls", []),
        ("cpus", []),
        ("arm", "bad"),
    ):
        changed = deepcopy(doc)
        changed["rounds"][0]["entries"]["current"][key] = value
        try:
            audit_warm(changed, tier, first, sources)
        except ValueError:
            continue
        raise ValueError("warm corruption " + key)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REV and pins["run"] == RUN, "campaign")
    sources = pins["sources"]
    require(set(sources) == set(FILES) and set(pins["records"]) == set(TIERS), "source list")
    for name, expected_hash in sources.items():
        if args.git:
            require(gitsha(REV, name) == expected_hash, name)
        elif name.startswith("docs/benchmarks/development356/"):
            require(sha(ROOT / name) == expected_hash, name)
    extra = {
        ".github/workflows/m17-warm.yml",
        *("docs/benchmarks/development356/" + k for k in ("warm.py", "warm.sh", "WARM.md")),
    }
    require(
        pins["warm_run"] == WARM_RUN
        and pins["warm_revision"] == WARM_REV
        and set(pins["warm_sources"]) == set(sources) | extra,
        "warm pins",
    )
    for name, v in pins["warm_sources"].items():
        require((sha(ROOT / name) if name in extra else sources[name]) == v, "warm sources")
        if args.git:
            require(gitsha(WARM_REV, name) == v, name)
    for tier in TIERS:
        path = HERE / (tier + ".json")
        doc = json.loads(path.read_bytes())
        require(
            path.read_bytes() == canonical(doc) + b"\n" and sha(path) == pins["records"][tier],
            "job log pin",
        )
        audit(doc, tier, sources)
        changes = negatives(doc, tier, sources)
        check_statistics(doc)
        warm(tier, doc, pins)
        print(f"{tier} passed 36 job and 100 color visits and rejected {changes + 5} corruptions")


if __name__ == "__main__":
    main()
