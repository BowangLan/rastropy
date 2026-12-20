"""Validate the entire paired design, isolated closes and independent reference results."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development363.stage import FILES
from docs.benchmarks.development363.study import VERSIONS, truth
from docs.benchmarks.development363.verify import check_gate
from docs.benchmarks.development364.storage import HERE, expected, identity
from docs.benchmarks.development364.study import ARMS, SCOPED, SOURCES, TASKS, orders, route

REVISION = "95afb1435ed367e9b59c44f8881e48ad677bce10"
RUN = 50590138203
REFERENCE = "588edac7c9d9bd3747948884bffb369ae0c618ef994f6a84e188348539e6e1a1"


def read(tier):
    require(tier in TASKS, "tier")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def environment(doc, ref, sources, wheel):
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
        require(item["host"] == host and item["inputs"] == ref["inputs"], "worker inputs")
        require(
            item["versions"] == VERSIONS and digest(canonical(item["reference"])) == REFERENCE,
            "stack",
        )
        b = item["build"]
        if name in SCOPED:
            require(item["wheel"] == wheel and set(wheel) == {"wheel", "native"}, "wheel")
            require(all(re.fullmatch("[0-9a-f]{64}", h) for h in wheel.values()), "binary")
            require(
                b
                and b == workers["both"]["build"]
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
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    for i in range(0, len(order), 10):
        block = order[i : i + 10]
        require(len(set(map(tuple, block))) == 10, "block size")
        require(all(Counter(row) == Counter(ARMS) for row in block), "round balance")
        require(all(Counter(x) == Counter(ARMS * 2) for x in zip(*block, strict=True)), "positions")
        neighbors = Counter(pair for row in block for pair in pairwise(row))
        require(neighbors == Counter(list(permutations(ARMS, 2)) * 2), "ordered pairs")

    gate = digest(canonical(doc["gate"]))
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(arms) == set(ARMS), "coverage")
        for name, row in arms.items():
            require(set(row) == {"times", "files", "calls", "rss", "output"}, "fields")
            require(row["output"] == gate, "observation")
            require(row["calls"] == ({} if i else route(tier, name)), "dispatch")
            require(type(row["rss"]) is int and row["rss"] > 0 and row["rss"] >= peaks[name], "RSS")
            peaks[name] = row["rss"]
            times, files = row["times"], row["files"]
            require(set(times) == {"job", "close", "call"}, "clocks")
            require(len(files) == len(FILES[tier]), "file count")
            for clock in (*times.values(), *files):
                require(set(clock) == {"cpu", "wall"}, "units")
                require(all(type(v) is int and v > 0 for v in clock.values()), "durations")
            for unit in ("cpu", "wall"):
                require(times["call"][unit] < times["job"][unit], "nesting")
                require(times["close"][unit] == sum(f[unit] for f in files), "sum of closes")
    return len(ARMS) * len(order)


def check(doc, tier, sources, wheel):
    require(doc["tier"] == tier, "tier")
    ref = truth(tier)
    environment(doc, ref, sources, wheel)
    gate = doc["gate"].copy()
    require(gate.pop("fields", None) == identity(*expected(tier)), "field bytes and layout")
    check_gate({"gate": gate}, tier, ref)
    return check_samples(doc)


def exercise(doc, checker):
    broken = [
        (("gate", "fields"), "changed"),
        (("warmup", "close", "calls", "close"), {}),
        (("warmup", "both", "calls", "job"), {}),
        (("warmup", "geodetic", "calls", "job"), {}),
        (("workers", "geodetic", "wheel"), {}),
        (("workers", "close", "build", "profile"), "debug"),
        (("samples", 1, "arms", "both", "files", 0, "wall"), 1),
        (("samples", 2, "arms", "close", "times", "close", "cpu"), 1),
        (("samples", 2, "arms", "close", "files"), []),
        (("samples", 2, "arms", "geodetic", "files", -1, "cpu"), False),
        (("tier",), "unknown"),
        (("host", "cpus"), [0, 1]),
        (("host", "revision"), "wrong"),
        (("sources",), {}),
        (("workers", "stock", "inputs"), {}),
        (("workers", "both", "reference"), {}),
        (("workers", "repeat", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "both", "wheel"), None),
        (("workers", "repeat", "wheel"), "injected"),
        (("workers", "both", "build", "fast_math"), True),
        (("workers", "both", "versions"), []),
        (("warmup", "both", "calls"), {}),
        (("warmup", "stock", "calls"), {"unplanned": 1}),
        (("samples", 0, "order"), []),
        (("samples", 1, "arms", "repeat", "times", "call", "cpu"), True),
        (("samples", 2, "arms", "stock", "times", "call", "wall"), 0),
        (("samples", 3, "arms", "both", "times", "job", "wall"), 1),
        (("samples", 4, "arms", "stock", "output"), "wrong"),
        (("samples", 5, "arms", "repeat", "rss"), 1),
        (("samples", -1, "arms", "both", "calls"), route(doc["tier"], "both")),
        (("samples", -1, "arms"), {}),
        (("samples", -1, "arms", "stock", "times"), {}),
        (("gate", "rows"), 1),
        (("gate", "xyz"), "wrong"),
        (("gate", "args"), "wrong"),
        (("gate", "state"), {}),
        (("gate", "output", "file"), "wrong"),
        (("gate", "output", "payload"), "wrong"),
        (("gate", "output", "units", 2), "Jy"),
        (("gate", "output", "size"), 1),
        (("gate", "output", "columns", 0), "wrong"),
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
        if name.startswith(("docs/benchmarks/development363/", "docs/benchmarks/development364/")):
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
    require(total == 550, "all jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
