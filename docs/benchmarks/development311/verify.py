"""Verify M17 identities, paired comparisons and dispatch from a full or shallow checkout."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
from statistics import median

from analysis import TIERS, analyze
from run import ARMS, FILES, HERE, PRIOR, SEED, canonical, expected, schedule, sha, validate

from docs.benchmarks.development275.schedule import ENV, ROOT, require

REV = "71e2a3508d86d287c6aceca66f92c433c7afdc3c"
RUN = 50197935152
OLD = {
    "wrapper": "05078f367dcef52f96b0b1be68158acef0905f302046011f0934faa6cfd41dd3",
    "sampler": "40622c98147c0bf27b1ec61fdf629d16f4b26afe62dd2378f3c906e1fd1e9495",
}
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
        and plan["prior"] == PRIOR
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
    require(set(builds) == set(ARMS[2:]) and OLD.items() <= builds["previous"].items(), "previous")
    for key, name in MODULES.items():
        require(builds["current"][key] == sources[name], "wrong wrapper")
    for key in ("binary", "wheel"):
        values = {b[key] for b in builds.values()}
        require(
            len(values) == 2 and all(re.fullmatch("[0-9a-f]{64}", v) for v in values),
            "wrong binary",
        )
    groups = doc["rounds"]
    require(len(groups) == len(schedule()) == 9, "rounds")
    for i, (group, order) in enumerate(zip(groups, schedule(), strict=True)):
        entries = group["entries"]
        require(
            group["order"] == order and set(entries) == set(order) and group["index"] == i, "order"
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
        "plan.prior": "bad",
        "plan.sources": {},
        "plan.digest": "bad",
        "plan.builds.current.sampler": "bad",
        "plan.builds.previous.wheel": "bad",
        "rounds.3.order": list(ARMS) * 2,
        "rounds.2.index": 4,
        "rounds.0.entries.current.calls": [],
        "rounds.0.entries.stock.binary": "unexpected",
        "rounds.7.entries.previous.status.fused": 2,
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
    trial = analyze(changed)
    for field in ("wall", "final"):
        require(trial[field]["decisions"] == ["Unstable repeat"] * 2, "repeat suppression")
    return len(mutations)


def check_statistics(doc):
    measured = doc["rounds"][1:]
    summary = analyze(doc)
    for field in ("wall", "final"):

        def read(g, arm):
            c = g["entries"][arm]["clocks"]
            return c["wall"] if field == "wall" else c["stages"][-1]

        for arm in ARMS:
            ref = median(read(g, arm) for g in measured) / 1e9
            require(ref == summary[field]["seconds"][arm], "median time")
        comparisons = (("stock", "control"), ("stock", "current"), ("previous", "current"))
        for (a, b), (point, lo, hi) in zip(comparisons, summary[field]["ratios"], strict=True):
            raw = median(read(g, a) / read(g, b) for g in measured)
            require(raw == point and lo <= raw <= hi, "paired ratio")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REV and pins["run"] == RUN, "archive identity")
    sources = pins["sources"]
    require(set(sources) == set(FILES), "manifest")
    for file, checksum in sources.items():
        if file.startswith(("docs/", "benchmarks/")):
            require(sha(ROOT / file) == checksum, "driver drift " + file)
        if args.git:
            require(gitsha(REV, file) == checksum, "historical source " + file)
    if args.git:
        require(all(gitsha(PRIOR, name) == OLD[k] for k, name in MODULES.items()), "prior sources")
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
