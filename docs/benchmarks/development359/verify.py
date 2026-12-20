"""Verify the two release builds, 12 balanced rounds and exact reference outputs."""

import argparse
import json
import re
import subprocess
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.development309.run import CASES, SIZES, batch, canonical, digest, expected
from docs.benchmarks.development359.run import ARMS, BLOCKS, HERE, PRIOR, SOURCES

REVISION = "289e53bac3d12ed133cf54dad91286ad00f98660"


def check(tier, doc, earlier, checksums):
    require(doc["tier"] == tier and doc["prior"] == PRIOR, "case identity")
    require(doc["gate"] == earlier["gate"], "independent Astropy observation")
    require(doc["sources"] == checksums and set(checksums) == set(SOURCES), "source identity")
    host = doc["host"]
    require(
        host["environment"] == ENV
        and host["python"] == "3.12.16"
        and host["model"]
        and host["revision"] == REVISION
        and "x86_64" in host["platform"]
        and "Linux" in host["platform"]
        and len(host["cpus"]) == 1
        and host["schedule"] == checksums["docs/benchmarks/development275/schedule.py"],
        "host",
    )
    builds = doc["builds"]
    prior = builds["prior"]
    require(
        prior["profile"] == "release"
        and prior["kernel_threads"] == 1
        and not prior["fast_math"]
        and not prior["debug_assertions"]
        and "jackknife_variance_lanes" not in prior,
        "build flags",
    )
    require(
        builds["current"]
        == dict(prior, jackknife_variance_lanes=8, jackknife_variance_min_rows=512),
        "builds",
    )
    workers = doc["processes"]
    require(set(workers) == set(ARMS) and len({w["pid"] for w in workers.values()}) == 4, "workers")
    for arm, w in workers.items():
        if arm in builds:
            require(re.fullmatch(r"[a-f0-9]{64}", w["binary"]), "binary")
        else:
            require(w["binary"] is None, "stock isolation")
        require(w["host"] == host, "worker host")
        for field, value in earlier["profile"].items():
            if field != "host":
                require(w[field] == value, "worker " + field)
    require(workers["prior"]["binary"] != workers["current"]["binary"], "wheel separation")
    n, groups, _, total_bytes = SIZES[tier]
    local = json.loads((HERE / "independent.json").read_bytes())
    require(local["build"]["jackknife_variance_lanes"] == 4, "local 4-lane controls")
    per_row = local["trials"][tier]
    require(
        doc["independent"] == dict(per_row, binary=workers["current"]["binary"])
        and per_row["rows"] == n
        and per_row["bins"] == groups
        and 8 * per_row["squares"] == total_bytes
        and re.fullmatch(r"[a-f0-9]{64}", per_row["digest"]),
        "NumPy rows on two CPUs",
    )
    schedule = orders(ARMS, BLOCKS)
    require([s["order"] for s in doc["samples"]] == schedule, "round order")
    total = 0
    peak = dict.fromkeys(ARMS, 0)
    for index, visit in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(visit) == set(ARMS), "arms")
        for arm in ARMS:
            group = visit[arm]
            require(set(group) == set(CASES), "timed operations")
            mode = "current" if arm == "prior" else arm
            for case in CASES:
                row = group[case]
                require(
                    set(row) == {"calls", "count", "output", "cpu", "wall", "rss_kib"}, "fields"
                )
                require(row["calls"] == ({} if index else expected(mode, tier, case)), "trace")
                require(row["count"] == (batch(mode, tier, case) if index else 1), "batch")
                require(row["output"] == digest(canonical(doc["gate"][case])), "changed output")
                for key in ("count", "cpu", "wall", "rss_kib"):
                    require(type(row[key]) is int and row[key] > 0, "clock or count")
                require(row["rss_kib"] >= peak[arm], "decreasing peak")
                peak[arm] = row["rss_kib"]
                total += row["count"]
    return total


def exercise(doc, check_record):
    for path, value in [
        (("samples", 0, "order"), []),
        (("samples", 1, "arms", "prior", "std", "count"), 0),
        (("samples", 2, "arms", "current", "survey", "output"), "0" * 64),
        (("samples", 3, "arms", "stock", "median", "wall"), -1),
        (("warmup", "current", "std", "calls"), {}),
        (("processes", "prior", "binary"), doc["processes"]["current"]["binary"]),
        (("independent", "digest"), "1" * 64),
        (("gate", "survey", "table"), "2" * 64),
        (("builds", "current", "jackknife_variance_lanes"), 1),
    ]:
        record = deepcopy(doc)
        ptr = record
        for key in path[:-1]:
            ptr = ptr[key]
        ptr[path[-1]] = value
        try:
            check_record(record)
        except ValueError:
            continue
        raise AssertionError(f"undetected change at {path}")


def verify(git=False):
    pins = json.loads((HERE / "pins.json").read_bytes())
    earlier = json.loads((HERE.parent / "development309/local.json").read_bytes())
    sources = json.loads((HERE / "medium.json").read_bytes())["sources"]
    require(set(sources) == set(SOURCES), "known paths")
    if git:
        for name, value in sources.items():
            content = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(digest(content) == value, name)
    for tier in SIZES:
        path = HERE / (tier + ".json")
        require(sha(path) == pins[tier], "hosted report digest")
        record = json.loads(path.read_bytes())

        def check_record(candidate, tier=tier):
            return check(tier, candidate, earlier[tier], sources)

        n = check_record(record)
        exercise(record, check_record)
        print(tier, n, "public calls or complete analyses, 9 modifications rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
