"""Verify every DR24 trace, clock and source identity, then mutate the records."""

import argparse
import json
import re
import subprocess
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development361.analysis import REVISION, RUN, read
from docs.benchmarks.development361.check_hosts import check_hosts
from docs.benchmarks.development361.study import (
    ARMS,
    BLOCKS,
    CASES,
    FILE,
    HERE,
    SELECTED,
    SHA,
    SIZES,
    SOURCES,
    TASKS,
    expected,
)

ASTROPY = {
    "astropy.coordinates.angles.core": (
        "6c94c896b4ffe43c8e591df3973241530b1ec29294d4dbcfef681fa2c90fc940"
    ),
    "astropy.coordinates.sky_coordinate": (
        "f5a10d5a1e20fb426af44c0d5fe52f5f42a925d5898aadb8fb0b54145fa1322c"
    ),
    "astropy.table.table": "d2d7b0b644c84ad095802ba394cba0988527e53d30ce191e75c12fcebf6bb611",
    "astropy.units.quantity": "a5b0a0803597c68f3f048deec51db5a07a134739f50baf8e6d228bb62bce3597",
}


def check_host(doc, sources, binary):
    host = doc["host"]
    require(host["python"] == "3.12.16" and host["environment"] == ENV, "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "platform")
    require(host["model"] and len(host["cpus"]) == 1 and host["revision"] == REVISION, "host")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "orders")
    workers = doc["processes"]
    require(set(workers) == set(ARMS) and len({w["pid"] for w in workers.values()}) == 4, "pids")
    for arm, worker in workers.items():
        require(worker["host"] == host and worker["inputs"] == {FILE: SHA}, "environment")
        require(worker["reference"] == ASTROPY, "Astropy files")
        require(worker["versions"] == ["7.2.4", "2.5.5", "23.0.0"], "versions")
        require(worker["margin"] == workers["stock"]["margin"] > 1e-10, "threshold")
        if arm == "current":
            b = worker["build"]
            require(worker["binary"] == binary and re.fullmatch(r"[0-9a-f]{64}", binary), "wheel")
            require(
                b
                and b["profile"] == "release"
                and b["opt_level"] == "3"
                and not b["fast_math"]
                and not b["debug_assertions"]
                and b["target"] == "x86_64-unknown-linux-gnu"
                and b["kernel_threads"] == 1,
                "build",
            )
        else:
            require(worker["binary"] is None and worker["build"] is None, "stock isolation")


def check_gate(gate, task, ref):
    require(set(gate) == set(CASES), "gate cases")
    positions, catalog, table = (gate[k] for k in CASES)
    require(positions["rows"] == ref["rows"] == SIZES[task], "row count")
    require(positions["input"] == ref["input"][1:], "coordinate order")
    require(
        positions["frame"] == "icrs" and positions["rep"] == "UnitSphericalRepresentation", "frame"
    )
    require(positions["layout"] == [["<f8", [8], 1287]] * 2, "component storage")
    require(positions["keys"] == ["_extra_frameattr_names", "_sky_coord_frame"], "keys")
    require(catalog["rows"] == table["rows"] == ref["selected"] == SELECTED[task], "selection")
    require(catalog["fields"][:3] == ref["output"], "selected positions and ids")
    require(catalog["names"] == ["objectid", "ra", "dec", "radius"], "catalog fields")
    require(catalog["kind"] == ["Column", "Longitude", "Latitude", "Angle"], "types")
    require(catalog["units"] == ["None", "deg", "deg", "deg"], "units")
    require(catalog["strides"] == [[8]] * 4, "strides")
    for key in ("fields", "units", "strides", "names", "kind"):
        require(table[key] == [catalog[key][i] for i in (0, 3)], "radius table")
    # One primary and two binary table header blocks, including QTable metadata.
    require(catalog["bytes"] == (3 + (32 * SELECTED[task] + 2879) // 2880) * 2880, "FITS layout")
    for d in (catalog["file"], *catalog["fields"]):
        require(re.fullmatch(r"[0-9a-f]{64}", d) is not None, "digest")


def check(doc, task, ref, sources, binary):
    require(doc["task"] == task and doc["sources"] == sources, "source")
    check_host(doc, sources, binary)
    check_gate(doc["gate"], task, ref)
    schedule = orders(ARMS, BLOCKS[task])
    require([s["order"] for s in doc["samples"]] == schedule, "order")
    hashes = {k: digest(canonical(v)) for k, v in doc["gate"].items()}
    peaks = dict.fromkeys(ARMS, 0)
    for i, visit in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(visit) == set(ARMS), "arms")
        for arm, items in visit.items():
            require(set(items) == set(CASES), "cases")
            for case in CASES:
                row = items[case]
                keys = {"cpu", "wall", "rss", "calls", "output", "count"}
                if case == "positions":
                    keys.add("cache")
                    require(
                        row["cache"] == (6 if arm == "array" else 6 * SIZES[task] + 10), "cache"
                    )
                require(set(row) == keys, "sample schema")
                require(row["count"] == 1 and type(row["count"]) is int, "count")
                require(row["output"] == hashes[case], "output")
                require(row["calls"] == ({} if i else expected(case, arm)), "dispatch")
                for k in ("cpu", "wall", "rss"):
                    require(type(row[k]) is int and row[k] > 0, k)
                require(row["rss"] >= peaks[arm], "peak")
                peaks[arm] = row["rss"]
            for clock in ("cpu", "wall"):
                require(items["positions"][clock] < items["catalog"][clock], "nested timing")
    return len(schedule) * len(ARMS)


def exercise(doc, checker):
    changes = (
        (("samples", 0, "order"), []),
        (("samples", 1, "arms", "current", "table", "wall"), True),
        (("samples", 2, "arms", "control", "catalog", "cpu"), 0),
        (("samples", 3, "arms", "current", "positions", "cache"), 6),
        (("samples", 4, "arms", "array", "table", "output"), "0" * 64),
        (("samples", 5, "arms", "stock", "positions", "wall"), 10**17),
        (("samples", 6, "arms", "current", "catalog", "rss"), 1),
        (("samples", 7, "arms", "current", "catalog", "count"), 2),
        (("samples", 8, "arms", "current", "positions", "calls"), {"unplanned": 1}),
        (("warmup", "current", "table", "calls"), {}),
        (("warmup", "current"), {}),
        (("processes", "stock", "binary"), "f" * 64),
        (("processes", "control", "inputs"), {}),
        (("processes", "current", "binary"), None),
        (("processes", "control", "margin"), 0.0),
        (("processes", "array", "reference"), {}),
        (("host", "cpus"), [0, 1]),
        (("gate", "positions", "input", 0), "bad"),
        (("gate", "table", "fields", 0), "bad"),
        (("gate", "catalog", "rows"), 42),
        (("gate", "catalog", "bytes"), 0),
        (("sources", "Cargo.lock"), ""),
    )
    for keys, bad in changes:
        broken = deepcopy(doc)
        dest = broken
        for key in keys[:-1]:
            dest = dest[key]
        dest[keys[-1]] = bad
        try:
            checker(broken)
        except ValueError:
            continue
        raise AssertionError(f"accepted damaged sample at {keys}")
    return len(changes)


def verify(git=False):
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REVISION and pins["run"] == RUN, "study")
    require(set(pins["files"]) == set(TASKS), "sizes")
    sources = read("medium")["sources"]
    require(set(sources) == set(SOURCES), "source set")
    ref_file = HERE / "reference.json"
    require(sha(ref_file) == sources[str(ref_file.relative_to(ROOT))], "pinned selection")
    reference = json.loads(ref_file.read_bytes())
    require(set(reference) == set(TASKS), "reference coverage")
    if git:
        for name, fingerprint in sources.items():
            data = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(digest(data) == fingerprint, name)
    total = 0
    for task in TASKS:
        path = HERE / f"{task}.json"
        require(sha(path) == pins["files"][task], "job digest")
        doc = read(task)
        require(path.read_bytes() == canonical(doc) + b"\n", "canonical JSON")

        def checker(record, task=task):
            return check(record, task, reference[task], sources, pins["binary"][task])

        visits = checker(doc)
        n = exercise(doc, checker)
        print(
            task, visits, "complete catalogs and separate QTables,", n, "altered records rejected"
        )
        total += visits
    require(total == 240, "all visits")
    check_hosts(pins["hosts"], git)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
