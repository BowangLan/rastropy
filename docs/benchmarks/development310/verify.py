"""Audit the hosted single-CPU solar runs, including the unscored preflights."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import combinations_with_replacement, pairwise, permutations
from math import factorial, prod
from statistics import median

from analysis import summary
from run import (
    ARMS,
    CASES,
    FITS,
    HERE,
    PRIOR,
    ROOT,
    SEED,
    SOLAR,
    SOURCE,
    require,
    schedule,
    sha,
    sources,
    validate,
)

from docs.benchmarks.development275.schedule import ENV

BUILDS = {
    "initial.json": ("9503e620b7763cbd8bce3d54945a0a08233d60fb", 50191306449),
    "measurements.json": ("0ebcedfeb619487ee1bc23b2b80f64d3bc411fc1", 50192080423),
}
PREVIOUS = {
    "wrapper": "c22e4727280ba7272f059aa5d69de67e055248e6163c9f06ab601d46e0af841e",
    "geometry": "feadab43062a83d48d92c0238f61a1f269bcc4e98ded5ef7783da139ef988ef0",
}
VERSIONS = dict(
    astropy="7.2.4",
    erfa="2.0.1.5",
    matplotlib="3.11.2",
    numpy="2.5.5",
    reproject="0.21.0",
    scipy="1.18.1",
    sunpy="8.0.1",
)
LIMITS = dict(medium=(1024, 486416), large=(2048, 1945594), super=(4096, 7782281))


def digest(x):
    return type(x) is str and re.fullmatch("[0-9a-f]{64}", x)


def git_digest(revision, path):
    raw = subprocess.check_output(["git", "show", revision + ":" + path], cwd=ROOT)
    return hashlib.sha256(raw).hexdigest()


def audit(data, revision, hashes, archive):
    plan = data["plan"]
    host = plan["host"]
    require(
        host["revision"] == revision
        and plan["prior"] == PRIOR
        and plan["seed"] == SEED
        and host["python"] == "3.12.16"
        and host["environment"] == ENV
        and "x86_64" in host["platform"]
        and "Linux" in host["platform"]
        and len(host["cpus"]) == 1
        and host["cpus"][0] >= 0
        and host["model"]
        and host["schedule"] == hashes["docs/benchmarks/development275/schedule.py"],
        "wrong builds, schedule or host",
    )
    require(
        plan["sources"] == hashes and plan["source"] == SOURCE and plan["sample"] == FITS,
        "source or sample",
    )
    builds = plan["builds"]
    require(set(builds) == {"previous", "current"}, "build selection")
    for key in ("native", "wheel"):
        headers = {b[key] for b in builds.values()}
        require(len(headers) == 2 and all(map(digest, headers)), "binary identity")
    require(PREVIOUS.items() <= builds["previous"].items(), "previous build")
    require(
        builds["current"]["wrapper"] == hashes["src/rastropy/_geometry.py"]
        and builds["current"]["geometry"] == hashes["rust/src/geometry.rs"],
        "current build",
    )
    grids = plan["grids"]
    require(grids["radius_m"] == "0x1.1ad5d3e7cc2b3p+37", "observer")
    for name, (n, count) in LIMITS.items():
        info = grids[name]
        require(
            info["shape"] == [n, n, 3] and info["visible"] == count and digest(info["sha256"]),
            "prepared coordinates",
        )

    rounds = data["rounds"]
    expect = schedule()
    require(len(rounds) == len(expect) == 9, "round count")
    first = rounds[0]["entries"]["stock"]
    gallery = first["series"]["gallery"]
    require(first["versions"] == VERSIONS, "versions")
    require(
        gallery["arrays"] == archive["arrays"] and gallery["counts"] == archive["counts"],
        "historical gallery maps and plots",
    )
    require(gallery["checkpoints"] == archive["checkpoints"], "historical state checkpoints")
    require(digest(gallery["output"]) and gallery["warnings"], "gallery record")
    for case in LIMITS:
        hashes_out = first["series"][case]["arrays"]
        require(len(hashes_out) == 3 and all(map(digest, hashes_out)), "missing component")
    for index, (group, order) in enumerate(zip(rounds, expect, strict=True)):
        require(
            group["index"] == index
            and group["order"] == order
            and set(group["entries"]) == set(ARMS),
            "round order or membership",
        )
        for arm in ARMS:
            entry = group["entries"][arm]
            validate(entry, arm, index == 0, first, plan)
            peaks = [entry["series"][k]["peak_kib"] for k in CASES]
            require(peaks == sorted(peaks), "decreasing high water mark")
    controls = rounds[0]["entries"]

    def trace(arm):
        return [
            r
            for r in controls[arm]["series"]["gallery"]["calls"]
            if r[0].split(".")[-1] not in ("add", "sub")
        ]

    require(trace("previous") == trace("current"), "unexpected change in other geometry routes")
    for i in range(4):
        require(Counter(r[i] for r in expect[1:]) == dict.fromkeys(ARMS, 2), "unbalanced position")
    require(
        Counter(p for r in expect[1:] for p in pairwise(r))
        == dict.fromkeys(permutations(ARMS, 2), 2),
        "unbalanced transitions",
    )


def negatives(data, *args):
    past = "rounds.0.entries.current.series."
    later = "rounds.6.entries.control."
    corruptions = {
        "plan.host.cpus": [0, 1],
        "plan.builds.current.native": "bad",
        "plan.host.environment": {},
        "plan.source": "bad",
        "plan.prior": "bad",
        "plan.grids.large.visible": 0,
        "plan.grids.super.shape": [2048, 2048, 3],
        "plan.sources": {},
        "rounds.2.order": list(ARMS) * 2,
        "rounds.3.index": 2,
        past + "gallery.checkpoints": [],
        past + "gallery.calls": [],
        past + "super.calls": [],
        later + "native": "unexpected",
        later + "versions": {},
        later + "series.gallery.output": "bad",
        later + "series.gallery.warnings": [],
        later + "series.large.arrays": [],
        later + "series.super.wall_ns": 0,
        later + "series.medium.cpu_ns": -1,
        later + "series.large.peak_kib": 1,
    }
    for path, replacement in corruptions.items():
        changed = deepcopy(data)
        parent = changed
        *parts, key = path.split(".")
        for item in parts:
            parent = parent[int(item) if item.isdecimal() else item]
        require(key in parent and parent[key] != replacement, "ineffective mutation")
        parent[key] = replacement
        try:
            audit(changed, *args)
        except ValueError:
            continue
        raise ValueError("accepted corruption of " + path)
    # A genuine slow reference repeat must suppress both speed verdicts.
    slow = deepcopy(data)
    for r in slow["rounds"][1:]:
        for case in CASES:
            r["entries"]["control"]["series"][case]["wall_ns"] *= 4
    require(
        all(r["decisions"] == ["Unstable control"] * 2 for r in summary(slow)),
        "control suppression",
    )
    return len(corruptions)


def check_bootstrap(data):
    """Cross-check the archived Monte Carlo estimates with exact resampling weights."""
    rounds = data["rounds"][1:]
    require(len(rounds) == 8, "bootstrap sample size")
    # Each sorted draw represents 8! / product(multiplicity!) ordered draws.
    # Only the two middle ranks contribute to the median of eight observations.
    mass = Counter()
    for ranks in combinations_with_replacement(range(8), 8):
        multiplicities = Counter(ranks).values()
        mass[ranks[3:5]] += factorial(8) // prod(factorial(m) for m in multiplicities)
    require(sum(mass.values()) == 8**8, "bootstrap mass")

    def exact(case, top, bottom):
        def clock(r, key):
            return r["entries"][key]["series"][case]["wall_ns"]

        x = sorted(Fraction(clock(r, top), clock(r, bottom)) for r in rounds)
        distribution = sorted(((x[i] + x[j]) / 2, n) for (i, j), n in mass.items())

        def quantile(numerator):
            count = 0
            for value, weight in distribution:
                count += weight
                if 40 * count >= numerator * 8**8:
                    return value
            raise ValueError("missing bootstrap quantile")

        return median(x), quantile(1), quantile(39)

    pairs = (("stock", "control"), ("stock", "current"), ("previous", "current"))
    for case, row in zip(CASES, summary(data), strict=True):
        for pair, estimate in zip(pairs, row["ratios"], strict=True):
            truth = exact(case, *pair)
            # Agreement at report precision is specific to these two archives.
            for target, observed in zip(truth, estimate, strict=True):
                require(f"{float(target):.3f}" == f"{observed:.3f}", f"{case} {pair} bootstrap")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true", help="also inspect both measured commits")
    args = parser.parse_args()
    pins = json.loads((HERE / "pins.json").read_bytes())
    archive = json.loads((SOLAR / "measurements.json").read_bytes())["rounds"][0]["entries"][
        "stock"
    ]
    tracked = sources()
    comparisons = []
    for name, (revision, run) in BUILDS.items():
        pin = pins[name]
        path = HERE / name
        require(sha(path) == pin["sha256"] and run == pin["run"], "pinned measurements")
        data = json.loads(path.read_bytes())
        hashes = {**pins["shared"], **pin["changed"]}
        require(set(hashes) == set(tracked) and all(map(digest, hashes.values())), "manifest")
        for file, checksum in hashes.items():
            if args.git:
                require(git_digest(revision, file) == checksum, "measured tree " + file)
            if file.startswith("docs/benchmarks/"):
                require(tracked[file] == checksum, "measuring code changed " + file)
        params = revision, hashes, archive["series"]["gallery"]
        audit(data, *params)
        check_bootstrap(data)
        baseline = data["rounds"][0]["entries"]["stock"]["series"]
        comparisons.append((data["plan"]["grids"], {k: v["arrays"] for k, v in baseline.items()}))
        warning_count = 7 if name == "initial.json" else 1
        require(len(baseline["gallery"]["warnings"]) == warning_count, "archived warnings")
        count = negatives(data, *params)
        print(f"{name} verified 36 processes, 144 cases and {count} rejection checks")
    require(comparisons[0] == comparisons[1], "grid, component or image drift between hosts")


if __name__ == "__main__":
    main()
