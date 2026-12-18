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

from docs.benchmarks.development275.schedule import ENV
from docs.benchmarks.development330.analysis import summary
from docs.benchmarks.development330.run import (
    ARMS,
    CASES,
    FITS,
    HERE,
    INITIAL,
    PRIOR,
    ROOT,
    SEED,
    SOLAR,
    SOURCE,
    STAGES,
    require,
    schedule,
    sha,
    sources,
    validate,
)

REVISION = "ea177b864c163778e72b8c7640292f7f79ff7474"
CAMPAIGNS = (
    ("initial", "initial-pins.json", INITIAL, 50283549415),
    ("measurements", "pins.json", REVISION, 50285581939),
)
PREVIOUS = {
    "wrapper": "e3d6e3a0e866217d2ee79311cf131685d952612bc1151c3994a29b6bebc5792c",
    "geometry": "12b95fc5217ada6bced28d2cdff65235e4a6e736b0b712f8506c634f0824dc23",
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
        require(len(hashes_out) == 6 and all(map(digest, hashes_out)), "missing component")
        for stage, length in zip(STAGES, (1, 1, 3, 1), strict=True):
            part = first["series"][f"{case}_{stage}"]["arrays"]
            require(len(part) == length, "incorrect stage output count")
        require(hashes_out[1] == hashes_out[4], "norm and sky distance")
    for index, (group, order) in enumerate(zip(rounds, expect, strict=True)):
        require(
            group["index"] == index
            and group["order"] == order
            and set(group["entries"]) == set(ARMS),
            "round order or membership",
        )
        for arm in ARMS:
            entry = group["entries"][arm]
            try:
                validate(entry, arm, index == 0, first, plan)
            except (KeyError, TypeError) as exc:
                raise ValueError("invalid record") from exc
            peaks = [entry["series"][k]["peak_kib"] for k in CASES]
            require(peaks == sorted(peaks), "decreasing high water mark")
    controls = rounds[0]["entries"]

    def trace(arm):
        return [
            r for r in controls[arm]["series"]["gallery"]["calls"] if not r[0].endswith(".norm")
        ]

    require(trace("previous") == trace("current"), "unexpected change in other geometry routes")
    for arm, expected in (("previous", 626), ("current", 615 if revision == INITIAL else 626)):
        calls = controls[arm]["series"]["gallery"]["calls"]
        require(
            ["coordinates.CartesianRepresentation.norm", "astropy", "reference", expected] in calls,
            "norm fallback count",
        )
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
        past + "medium_polar.arrays": [],
        past + "large_norm.cpu_ns": 10**15,
        past + "super_xyz.wall_ns": 10**15,
        past + "super_rotate.peak_kib": 1,
        past + "medium_norm.calls": ["dispatch outside preflight trace"],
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

        return median(x), distribution

    pairs = (("stock", "control"), ("stock", "current"), ("previous", "current"))
    for case, row in zip(CASES, summary(data), strict=True):
        for pair, estimate in zip(pairs, row["ratios"], strict=True):
            mid, distribution = exact(case, *pair)
            require(abs(float(mid) - estimate[0]) <= 1e-12, "paired median")
            # A percentile can land anywhere within a jump of the exact CDF.
            # Permit a 1 percentage point sampling error in the 10,000 draws.
            for target, q in zip(estimate[1:], (0.025, 0.975), strict=True):
                lower = sum(w for x, w in distribution if float(x) < target - 1e-12) / 8**8
                upper = sum(w for x, w in distribution if float(x) <= target + 1e-12) / 8**8
                require(lower - 0.01 <= q <= upper + 0.01, f"{case} {pair} bootstrap")


def verify_campaign(name, manifest, revision, run, *, git=False):
    pins = json.loads((HERE / manifest).read_bytes())
    archive = json.loads((SOLAR / "measurements.json").read_bytes())["rounds"][0]["entries"][
        "stock"
    ]
    tracked = sources()
    path = HERE / f"{name}.json"
    require(sha(path) == pins["sha256"] and run == pins["run"], "pinned measurements")
    data = json.loads(path.read_bytes())
    hashes = pins["sources"]
    require(set(hashes) == set(tracked) and all(map(digest, hashes.values())), "manifest")
    for file, checksum in hashes.items():
        if git:
            require(git_digest(revision, file) == checksum, "measured tree " + file)
        if revision == REVISION and file.startswith("docs/benchmarks/"):
            require(tracked[file] == checksum, "measuring code changed " + file)
    params = revision, hashes, archive["series"]["gallery"]
    audit(data, *params)
    check_bootstrap(data)
    count = negatives(data, *params)
    print(f"{name} verified 36 processes, 576 timing records, 48 ratios and {count} rejections")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true", help="also inspect the measured commits")
    args = parser.parse_args()
    if args.git:
        require(git_digest(PRIOR, "rust/src/geometry.rs") == PREVIOUS["geometry"], "prior Rust")
        require(
            git_digest(PRIOR, "src/rastropy/_geometry.py") == PREVIOUS["wrapper"], "prior Python"
        )
    first, second = (verify_campaign(*item, git=args.git) for item in CAMPAIGNS)
    plans = first["plan"], second["plan"]
    for key in ("grids", "prior", "source", "sample", "seed"):
        require(plans[0][key] == plans[1][key], f"campaigns disagree on {key}")
    changed = {k for k, v in plans[0]["sources"].items() if plans[1]["sources"][k] != v}
    require(
        changed
        == {
            ".github/workflows/solar-axes.yml",
            "src/rastropy/_geometry.py",
            "docs/benchmarks/development330/METHOD.md",
            "docs/benchmarks/development330/run.py",
        },
        "unexpected source changes",
    )

    def arrays(doc):
        return {k: v["arrays"] for k, v in doc["rounds"][0]["entries"]["stock"]["series"].items()}

    require(arrays(first) == arrays(second), "different maps, pixels or grid outputs")


if __name__ == "__main__":
    main()
