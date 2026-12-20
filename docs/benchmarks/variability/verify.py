"""Audit every visit and bootstrap within each matched block of simulated light curves."""

import argparse
import hashlib
import json
import re
from math import sqrt
from statistics import NormalDist

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.record_checks import git_sources, paired
from docs.benchmarks.variability.neowise import FROZEN
from docs.benchmarks.variability.study import (
    ARMS,
    CLOCKS,
    FILES,
    HERE,
    LENGTHS,
    SEED,
    SHA,
    SIZES,
    verify,
)
from docs.benchmarks.variability.visit import batch_hash, visit
from examples.neowise_blocks import visits
from examples.sparse_survey import simulate

REVISION = "f83820ae231fea91cffb5bf65a03685ebe9dc93d"
RUN = 50657138067
JOBS = {"medium": 156311485781, "large": 156311485623, "super": 156311485409}
HASHES = {
    "medium": "aec8b125fd39af99cc3b179bd0dbe719f0ee8c06ad4ecd5fc92693c06fec55ca",
    "large": "ae9b966ba733c365234211288bf724049d176db2dcebf5b1668241bd18319c9a",
    "super": "60ef6cdb5842a5db68f198db194921a6033f62d99b778bde70e27cce850c2ebf",
}
PROJECT = "https://github.com/BowangLan/rastropy"


def verify_git():
    names = (HERE / "sources.txt").read_text().splitlines()
    files = git_sources(REVISION, FILES, names)
    for name in FILES:
        if name.startswith(("docs/", "examples/")):
            require(sha(ROOT / name) == files[name], name)
    return {"files": len(files), "combined": digest(canonical(files))}


def check_result(tier, doc):
    verify(doc)
    require(doc["tier"] == tier and tier in JOBS, "tier")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "run")
    h = doc["host"]
    require(h["revision"] == REVISION and h["environment"] == ENV, "host")
    require(len(h["cpus"]) == 1 and h["python"] == "3.12.16", "pin")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule")
    workers = doc["workers"]
    build = workers["rust"]["build"]
    require(build["opt_level"] == "3" and build["kernel_threads"] == 1, "release")
    require(not build["debug_assertions"] and set(doc["binaries"]) == {"wheel", "native"}, "build")
    mods = workers["stock"]["reference"]
    require(
        set(mods) == {"astropy.stats.bayesian_blocks", "numpy._core._multiarray_umath"}, "modules"
    )
    for key in (*doc["binaries"].values(), *mods.values(), doc["sources"]["combined"]):
        require(re.fullmatch(r"[a-f0-9]{64}", key), "digest")
    require(sha(FROZEN) == SHA, "archive input")
    template = visits(FROZEN)
    require(batch_hash(template[:3]).hex() == workers["stock"]["template"], "W1 template")
    for frame in doc["rounds"]:
        for field in ("input", "output"):
            require(re.fullmatch(r"[a-f0-9]{64}", frame["outcome"][field]), "arrays")
    for arm in ARMS:
        peaks = [row["arms"][arm]["kib"] for row in doc["rounds"]]
        require(peaks == sorted(peaks), "decreasing peak RSS")


def reconstruct(doc, solve=False):
    """Independently regenerate all simulated inputs or replay all fits on a release wheel."""
    template = visits(FROZEN)
    n = SIZES[doc["tier"]][0]
    if solve:
        import rastropy as rt
        from rastropy.stats import bayesian_blocks

    for frame in doc["rounds"]:
        draw = frame["draw"]
        expected = frame["outcome"]
        if solve:
            result, _, count = visit(template, n, draw, bayesian_blocks, rt)
            require(
                result == expected and count == n * len(LENGTHS), "replayed edges or detections"
            )
        else:
            h = hashlib.sha256()
            for length in LENGTHS:
                h.update(batch_hash(simulate(template, length, n, draw)))
            require(h.hexdigest() == expected["input"], "simulated input or labels")


def read(tier):
    raw = (HERE / f"{tier}.json").read_bytes()
    require(digest(raw) == HASHES[tier], "raw record digest")
    d = json.loads(raw)
    require(canonical(d) + b"\n" == raw, "canonical record")
    check_result(tier, d)
    return d


def wilson(hits, n):
    require(0 <= hits <= n and n > 0, "fraction")
    z = NormalDist().inv_cdf(0.975)
    p = hits / n
    center = (hits + z * z / 2) / (n + z * z)
    radius = z * sqrt(hits * (1 - p) + z * z / 4) / (n + z * z)
    # At 0/n and n/n a root is exactly at the endpoint. Computing the
    # sum or difference can otherwise exclude the sample proportion by an ulp.
    return [p, 0.0 if hits == 0 else center - radius, 1.0 if hits == n else center + radius]


def analyze(doc, length=None):
    """Sum within rounds before pairing. Do not pool lengths across rounds or hosts."""
    selection = list(range(len(LENGTHS))) if length is None else [LENGTHS.index(length)]
    frames = doc["rounds"][1:]
    samples = []
    cells = []
    for frame in frames:
        row = {}
        for arm in ARMS:
            matrix = frame["arms"][arm]["timings"]
            row[arm] = {k: sum(matrix[i][j] for i in selection) for j, k in enumerate(CLOCKS)}
        samples.append(row)
        cells.extend(frame["outcome"]["counts"][i] for i in selection)
    totals = {a: {k: sum(row[a][k] for row in samples) / 1e9 for k in CLOCKS} for a in ARMS}
    counts = {
        k: np.sum([v[k] for v in cells], axis=0).tolist() for k in ("flag", "split", "hit", "edges")
    }
    n = SIZES[doc["tier"]][0] * len(cells)
    counts["n"] = [n // 4] + [n // 20] * 15
    return dict(
        size=n,
        rounds=len(samples),
        seconds=totals,
        mib={a: max(r["arms"][a]["kib"] for r in frames) / 1024 for a in ARMS},
        clocks={k: paired(samples, SEED, ARMS, k) for k in CLOCKS},
        counts=counts,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--git", action="store_true", help="hash the measured commit, requires Git history"
    )
    p.add_argument("--inputs", action="store_true", help="regenerate all simulated curves")
    p.add_argument("--solve", action="store_true", help="also refit all curves with Rastropy")
    p.add_argument("tiers", nargs="*")
    args = p.parse_args()
    sources = verify_git() if args.git else None
    for tier in args.tiers or JOBS:
        d = read(tier)
        if sources is not None:
            require(d["sources"] == sources, "measured revision")
        if args.solve or args.inputs:
            reconstruct(d, args.solve)
        r = analyze(d)
        print(
            tier,
            r["size"],
            r["rounds"],
            r["clocks"]["wall"]["decision"],
            r["clocks"]["wall"]["ratio"],
        )


if __name__ == "__main__":
    main()
