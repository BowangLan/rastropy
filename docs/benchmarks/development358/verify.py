"""Replay every launch order, output fingerprint, trace, summary and interval."""

import hashlib
import json
from collections import Counter
from itertools import permutations
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import CATALOG, SIZES
from docs.benchmarks.development358.analysis import CASES, HERE, read
from docs.benchmarks.development358.check_outputs import SIZES as ECSV_BYTES
from docs.benchmarks.development358.check_outputs import reference
from rastropy._benchmark_report import ARMS, files, fingerprint

EMPTY = hashlib.sha256(b"").hexdigest()
VERSIONS = dict(astropy="7.2.4", numpy="2.5.5", python="3.12.16", rastropy="0.13.0")


def check(tier, doc):
    m = doc["measurements"]
    require(m["versions"] == VERSIONS and m["rounds"] == 24, "runtime")
    machine = m["system"]
    require(
        machine["threads"] == 1
        and len(machine["cpus"]) == 1
        and machine["model"]
        and machine["os"] == "Linux"
        and machine["machine"] == "x86_64",
        "CPU",
    )
    require(m["input_files"] == [dict(position=1, bytes=115951680, sha256=CATALOG)], "input")
    if tier == "maps":
        script, scopes = "sdss_redshift_maps.py", ["fits-header-copies", "fits-header-edits"]
        expected = {
            ("fits.Header.copy", "shallow cards"): 20,
            ("fits.Header.strip", "structural"): 20,
        }
        n, size = 20, 5299200
        tree = "dfb05b1739c7c35a9a9a765cf019f14edac0b4288c38bcdcd00a5298d4b5009d"
    else:
        script, scopes = "sdss_jackknife.py", ["jackknife"]
        expected = {
            ("stats.jackknife_stats", stat): SIZES[tier][1] for stat in ("mean", "median", "std")
        }
        n, size = 1, ECSV_BYTES[tier]
        tree = fingerprint([["sample.ecsv", size, reference(tier)]])
    require(
        m["script"] == script and m["script_sha256"] == sha(ROOT / "examples" / script), "script"
    )
    require(m["scopes"] == scopes, "scopes")
    result = dict(
        files=n, bytes=size, tree=tree, stdout=EMPTY, stderr=EMPTY, stdout_bytes=0, stderr_bytes=0
    )
    require(m["observed"] == result, "output identity")
    warmup, *rounds = m["visits"]
    trace = warmup[2]["dispatch"]
    require(
        len(trace) == len(expected)
        and all(row["backend"] == "rust" for row in trace)
        and {(row["operation"], row["reason"]): row["calls"] for row in trace} == expected,
        "dispatch",
    )
    # Check balance independently of the script runner's seeded shuffle.
    require(len(rounds) == 24, "rounds")
    for i in range(0, 24, 6):
        orders = [tuple(v["arm"] for v in block) for block in rounds[i : i + 6]]
        require(Counter(orders) == Counter(permutations(ARMS)), "balance")
    summary = doc["summary"]
    require(summary["bootstrap_samples"] == 10000 and summary["seed"] == 20261220, "resampling")
    times = [{v["arm"]: v["wall_ns"] for v in block} for block in rounds]
    for arm in ARMS:
        require(median(t[arm] for t in times) == summary["median_ns"][arm], "wall")
    draw = np.random.default_rng(20261220).integers(0, 24, size=(10000, 24))
    for arm in ("repeat", "rastropy"):
        ratios = [r["stock"] / r[arm] for r in times]
        scores = np.sort(np.asarray(ratios)[draw], axis=1)
        limits = np.percentile((scores[:, 11] + scores[:, 12]) / 2, [2.5, 97.5])
        require([median(ratios), *limits] == summary["stock_over_" + arm], "ratio")
    # This also checks the original schedule, the per-visit fingerprints and the verdict.
    raw = files(m)["report.json"]
    require(json.loads(raw) == doc and raw == (HERE / f"{tier}.json").read_bytes(), "replay")
    return len(m["visits"]) * 3


def main():
    pins = json.loads((HERE / "pins.json").read_bytes())
    count = 0
    for tier in CASES:
        require(sha(HERE / f"{tier}.json") == pins[tier], "published job digest")
        count += check(tier, read(tier))
    require(
        len({read(t)["measurements"]["system"]["native_sha256"] for t in CASES}) == 1,
        "same native binary",
    )
    require(len({read(t)["measurements"]["arguments_sha256"] for t in CASES}) == 4, "arguments")
    print(count, "fresh processes checked including warmups")


if __name__ == "__main__":
    main()
