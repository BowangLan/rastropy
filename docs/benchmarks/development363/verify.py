"""Fail closed on a changed sample order, clock, result, source, arm or control."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development363.study import (
    ARMS,
    HERE,
    SOURCES,
    TASKS,
    VERSIONS,
    clocks,
    orders,
    route,
    truth,
)

REVISION = "a69727dbeeb95436771500c192fa2603c3c15976"
RUN = 50587196402
REFERENCE = "dd19173289f823ed77089b808bd324a8a0d634b9ddb99f134e4cb10049b2dfd0"


def read(tier):
    require(tier in TASKS, "tier")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def check_gate(doc, tier, ref):
    sites = tier == "sites"
    identifiers = ("keys", "names", "labels", "aliases") if sites else ("start", "stop", "gaps")
    header = ["code", "name", "x", "y", "z"] if sites else ["START", "STOP", "X", "Y", "Z"]
    units = (["None", "None"] if sites else ["s", "s"]) + ["m", "m", "m"]
    expected = dict(
        rows=ref["rows"],
        xyz=ref["xyz"],
        args=ref["args"],
        state={k: ref[k] for k in identifiers},
        output=dict(
            file=ref["file"],
            size=ref["size"],
            payload=ref["payload"],
            columns=header,
            units=units,
        ),
    )
    require(doc["gate"] == expected, "science, schema and bytes")
    if not sites:
        require(0 < ref["max_radius_error_m"] < 2, "Earth radius")


def check_environment(doc, ref, sources, wheel):
    host = doc["host"]
    require(host["revision"] == REVISION and host["python"] == "3.12.16", "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "OS")
    require(host["model"] and len(host["cpus"]) == 1 and host["environment"] == ENV, "host")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "source")
    require(doc["sources"] == sources and set(sources) == set(SOURCES), "inputs")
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
        if name == "current":
            require(item["wheel"] == wheel and set(wheel) == {"wheel", "native"}, "wheel")
            require(all(re.fullmatch("[0-9a-f]{64}", h) for h in wheel.values()), "binary")
            require(
                b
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
    require(order == orders(tier), "fixed pairing")
    for i in range(0, len(order), 6):
        block = order[i : i + 6]
        require(set(map(tuple, block)) == set(permutations(ARMS)), "block")
        require(all(Counter(x) == Counter(ARMS * 2) for x in zip(*block, strict=True)), "positions")
        neighbors = Counter(pair for row in block for pair in pairwise(row))
        require(neighbors == Counter(list(permutations(ARMS, 2)) * 2), "ordered pairs")

    gate = digest(canonical(doc["gate"]))
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(arms) == set(ARMS), "coverage")
        for name, row in arms.items():
            require(set(row) == {"times", "calls", "rss", "output"}, "fields")
            require(row["output"] == gate, "observation")
            require(row["calls"] == ({} if i else route(tier, name)), "dispatch")
            require(type(row["rss"]) is int and row["rss"] > 0 and row["rss"] >= peaks[name], "RSS")
            peaks[name] = row["rss"]
            times = row["times"]
            require(set(times) == set(clocks(tier)), "clocks")
            for clock in times.values():
                require(set(clock) == {"cpu", "wall"}, "units")
                require(all(type(v) is int and v > 0 for v in clock.values()), "durations")
            for unit in ("cpu", "wall"):
                inner = times["registry" if tier == "sites" else "call"][unit]
                require(inner < times["job"][unit], "nesting")
    return len(ARMS) * len(order)


def check(doc, tier, sources, wheel):
    require(doc["tier"] == tier, "tier")
    ref = truth(tier)
    check_environment(doc, ref, sources, wheel)
    check_gate(doc, tier, ref)
    return check_samples(doc)


def exercise(doc, checker):
    broken = [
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
        (("samples", 1, "arms", "repeat", "times", "call", "cpu"), True),
        (("samples", 2, "arms", "stock", "times", "call", "wall"), 0),
        (("samples", 3, "arms", "current", "times", "job", "wall"), 1),
        (("samples", 4, "arms", "stock", "output"), "wrong"),
        (("samples", 5, "arms", "repeat", "rss"), 1),
        (("samples", -1, "arms", "current", "calls"), route(doc["tier"], "current")),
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
    require(set(pins["records"]) == set(pins["wheels"]) == set(TASKS), "record set")
    sources = read("sites")["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for name, expected in sources.items():
        if name.startswith("docs/benchmarks/development363/"):
            require(sha(ROOT / name) == expected, f"changed protocol {name}")
        if git:
            source = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(digest(source) == expected, name)
    total = 0
    for tier in TASKS:
        file = HERE / f"{tier}.json"
        doc = read(tier)
        require(sha(file) == pins["records"][tier], "raw job")
        require(file.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["wheels"][tier])

        n = checker(doc)
        invalid = exercise(doc, checker)
        total += n
        print(tier, n, "complete outputs,", invalid, "corruptions rejected")
    require(total == 540, "all jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
