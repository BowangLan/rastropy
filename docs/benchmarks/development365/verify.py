"""Validate the Gaia workload, evidence, order, clock nesting and execution path."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development365.study import (
    ARMS,
    CLOCKS,
    HERE,
    SIZES,
    SOURCES,
    TASKS,
    VERSIONS,
    orders,
    route,
    truth,
)

REVISION = "7e2f6d0311c774337adff5865f4fae18763ed83c"
RUN = 50594539933
REFERENCE = "e392a5e0e5263949d440cd47fb59ab5f0bca23e56972494bc1766ba80c40d1b2"


def read(tier):
    require(tier in TASKS, "tier")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def environment(doc, ref, sources, wheel):
    require(
        set(doc) == {"tier", "host", "sources", "workers", "gate", "warmup", "samples"},
        "record fields",
    )
    host = doc["host"]
    require(host["revision"] == REVISION and host["python"] == "3.12.16", "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "OS")
    require(host["model"] and len(host["cpus"]) == 1 and host["environment"] == ENV, "host")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "source")
    require(doc["sources"] == sources and set(sources) == set(SOURCES), "sources")
    workers = doc["workers"]
    require(set(workers) == set(ARMS), "arms")
    require(len({w["pid"] for w in workers.values()}) == len(ARMS), "distinct processes")
    for name, item in workers.items():
        require(type(item["pid"]) is int and item["pid"] > 0, "pid")
        require(item["host"] == host and item["inputs"] == ref["inputs"], "worker inputs")
        require(
            item["versions"] == VERSIONS and digest(canonical(item["reference"])) == REFERENCE,
            "stack",
        )
        b = item["build"]
        if name == "current":
            require(item["wheel"] == wheel and set(wheel) == {"wheel", "native"}, "wheel")
            require(all(re.fullmatch("[0-9a-f]{64}", h) for h in wheel.values()), "binary")
            require(
                b
                and b["crate_version"] == "0.13.0"
                and b["profile"] == "release"
                and b["opt_level"] == "3"
                and b["target"] == "x86_64-unknown-linux-gnu"
                and b["fast_math"] is b["debug_assertions"] is False
                and b["kernel_threads"] == 1,
                "Rust build",
            )
        else:
            require(item["wheel"] is b is None, "original isolation")


def check_samples(doc):
    tier = doc["tier"]
    require(all(set(row) == {"order", "arms"} for row in doc["samples"]), "sample fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    for i in range(0, len(order), 6):
        block = order[i : i + 6]
        require(set(map(tuple, block)) == set(permutations(ARMS)), "block size")
        require(all(Counter(row) == Counter(ARMS) for row in block), "round balance")
        require(all(Counter(x) == Counter(ARMS * 2) for x in zip(*block, strict=True)), "positions")
        neighbors = Counter(pair for row in block for pair in pairwise(row))
        require(neighbors == Counter(list(permutations(ARMS, 2)) * 2), "ordered pairs")

    ref = truth(tier)
    expected = {k: ref[k] for k in ("rows", "fits", "lengths", "state")}
    require(canonical(doc["gate"]) == canonical(expected), "stored evidence")
    gate = digest(canonical(expected))
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(arms) == set(ARMS), "coverage")
        for name, row in arms.items():
            expected_keys = {"times", "calls", "rss", "output"}
            if not i:
                expected_keys.add("parts")
            require(set(row) == expected_keys, "fields")
            require(row["output"] == gate, "observation")
            require(
                canonical(row["calls"]) == canonical({} if i else route(tier, name)), "dispatch"
            )
            require(type(row["rss"]) is int and row["rss"] > 0 and row["rss"] >= peaks[name], "RSS")
            peaks[name] = row["rss"]
            times = row["times"]
            require(set(times) == set(CLOCKS), "clocks")
            for stamp in times.values():
                duration(stamp)
            for unit in ("wall", "cpu"):
                require(times["job"][unit] > times["helper"][unit], "nested")
            if i == 0:
                require(set(row["parts"]) == set(CLOCKS), "warm-up clocks")
                for key, batch in row["parts"].items():
                    require(len(batch) == (1 if key == "job" else len(ref["lengths"])), "parts")
                    for stamp in batch:
                        duration(stamp)
                    for unit in ("wall", "cpu"):
                        require(times[key][unit] == sum(x[unit] for x in batch), "sum")
    return len(ARMS) * len(order)


def duration(clock):
    require(set(clock) == {"cpu", "wall"}, "units")
    require(all(type(v) is int and v > 0 for v in clock.values()), "clock value")


def check(doc, tier, sources, wheel):
    require(doc["tier"] == tier, "tier")
    ref = truth(tier)
    environment(doc, ref, sources, wheel)
    require(ref["rows"] == SIZES[tier] and len(ref["status"]) == len(ref["lengths"]), "row count")
    for n, counts in zip(ref["lengths"], ref["status"], strict=True):
        require(
            len(counts) == 2
            and sum(counts) == n
            and all(type(x) is int and x >= 0 for x in counts),
            "pmsafe",
        )
    return check_samples(doc)


def exercise(doc, checker):
    broken = [
        (("gate", "fits"), "wrong"),
        (("gate", "lengths", 0), 0),
        (("gate", "state"), "wrong"),
        (("gate", "rows"), 1),
        (("warmup", "current", "calls", "basis"), {}),
        (("warmup", "current", "calls", "job"), {}),
        (("warmup", "current", "calls", "motion"), {}),
        (("warmup", "current", "parts", "basis", 0, "cpu"), 1),
        (("warmup", "current", "parts", "job", 0, "wall"), 1),
        (("warmup", "repeat", "parts", "helper"), []),
        (("warmup", "stock", "parts", "motion", -1, "cpu"), False),
        (("workers", "current", "build", "debug_assertions"), True),
        (("workers", "current", "build", "profile"), "debug"),
        (("host", "python"), "3.11.0"),
        (("host", "schedule"), "wrong"),
        (("workers", "current", "pid"), False),
        (("samples", 0, "arms", "current", "times", "helper", "wall"), 10**20),
        (("samples", 0, "arms", "stock", "times", "motion", "wall"), -1),
        (("samples", 0, "arms", "repeat", "times", "basis", "cpu"), 1.5),
        (("samples", 1, "arms", "stock", "times", "job", "cpu"), 0),
        (("samples", 2, "arms", "current", "calls"), {"unauthorized": 1}),
        (("tier",), "unknown"),
        (("host", "cpus"), [0, 1]),
        (("host", "revision"), "wrong"),
        (("sources",), {}),
        (("workers", "stock", "inputs"), {}),
        (("workers", "current", "reference"), {}),
        (("workers", "repeat", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "current", "wheel"), None),
        (("workers", "repeat", "wheel"), "injected"),
        (("workers", "current", "build", "fast_math"), True),
        (("workers", "current", "versions"), []),
        (("warmup", "current", "calls"), {}),
        (("warmup", "stock", "calls"), {"unplanned": 1}),
        (("samples", 0, "order"), []),
        (("samples", 1, "arms", "repeat", "times", "helper", "cpu"), True),
        (("samples", 2, "arms", "stock", "times", "helper", "wall"), 0),
        (("samples", 3, "arms", "current", "times", "job", "wall"), 1),
        (("samples", 4, "arms", "stock", "output"), "wrong"),
        (("samples", 5, "arms", "repeat", "rss"), 1),
        (("samples", -1, "arms", "current", "calls"), route(doc["tier"], "current")),
        (("samples", -1, "arms"), {}),
        (("samples", -1, "arms", "stock", "times"), {}),
    ]
    for path, value in broken:
        altered = deepcopy(doc)
        node = altered
        for part in path[:-1]:
            node = node[part]
        node[path[-1]] = value
        try:
            checker(altered)
        except ValueError:
            continue
        raise AssertionError(f"accepted damaged record at {path}")
    return len(broken)


def verify(git):
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REVISION and pins["run"] == RUN, "identity")
    require(set(pins["records"]) == set(TASKS), "record set")
    sources = read("standard")["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for name, wanted in sources.items():
        if name.startswith("docs/benchmarks/development365/"):
            require(sha(ROOT / name) == wanted, f"changed protocol {name}")
        if git:
            source = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(digest(source) == wanted, name)
    total = 0
    for tier in TASKS:
        file = HERE / f"{tier}.json"
        doc = read(tier)
        require(doc["host"] == read("standard")["host"], "one machine")
        require(sha(file) == pins["records"][tier], "raw job")
        require(file.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["wheel"])

        n = checker(doc)
        invalid = exercise(doc, checker)
        total += n
        print(tier, n, "complete outputs,", invalid, "corruptions rejected")
    require(total == 288, "all jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
