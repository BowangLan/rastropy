"""Replay the SDSS design and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development367.study import (
    ARMS,
    CLOCKS,
    HERE,
    SOURCES,
    TASKS,
    TRIALS,
    VERSIONS,
    orders,
    route,
    truth,
)

REVISION = "861d69a89ccabfc5b131ae6164439a799e32fa96"
RUN = 50603621224
REFERENCE = "e61e3c86e7f57a26839af1d8182fc5f80f4c7c9fa55a6abe705aa7e5d56f2312"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    case = TRIALS[tier]
    require(ref["inputs"] == case.inputs, "file id")
    fields = ref["columns"]
    require(len(fields) == len({f["name"] for f in fields}) == case.fields, "unique fields")
    types = {"B": "|u1", "D": ">f8", "E": ">f4", "I": ">i2", "J": ">i4", "K": ">i8"}
    offset = strings = 0
    for field in fields:
        require(re.fullmatch(r"[1-9]?[0-9]?[ABDEIJK]", field["fmt"]), "FITS type")
        kind = field["fmt"][-1]
        count = int(field["fmt"][:-1] or "1")
        require(count >= 1 and field["offset"] == offset, "packed rows")
        shape = [case.rows]
        if kind == "A":
            strings += 1
            dtype = f"|S{count}"
            width = count
        else:
            dtype = types[kind]
            width = count * int(dtype[-1])
            if count > 1:
                shape.append(count)
        require(field["dtype"] == dtype and field["shape"] == shape, "field signature")
        require(field["width"] == width, "field bytes")
        for key in ("storage", "table"):
            require(re.fullmatch("[0-9a-f]{64}", field[key]), "content")
        require((field["storage"] != field["table"]) == (kind == "A"), "decoded text")
        offset += width
    require(offset == case.stride and strings == case.strings, "width and text fields")
    require(
        case.start + case.rows * offset <= case.size < case.start + case.rows * offset + 2880,
        "padding",
    )


def check_samples(doc):
    tier = doc["tier"]
    ref = truth(tier)
    protocol(ref, tier)
    gate = digest(canonical(ref))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "row fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    for i in range(0, len(order), 4):
        block = order[i : i + 4]
        require(all(Counter(row) == Counter(ARMS) for row in block), "complete rounds")
        require(all(Counter(x) == Counter(ARMS) for x in zip(*block, strict=True)), "positions")
        adjacent = Counter(pair for row in block for pair in pairwise(row))
        require(adjacent == Counter(permutations(ARMS, 2)), "neighbors")
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(r["arms"] for r in doc["samples"])]):
        require(set(arms) == set(ARMS), "workers")
        for name, row in arms.items():
            require(set(row) == {"times", "calls", "rss", "output"}, "visit fields")
            require(row["output"] == gate, "drift")
            require(
                canonical(row["calls"]) == canonical({} if i else route(name, tier)), "dispatch"
            )
            rss = row["rss"]
            require(type(rss) is int and rss > 0 and rss >= peaks[name], "RSS")
            peaks[name] = rss
            times = row["times"]
            require(set(times) == set(CLOCKS), "clocks")
            for stamp in times.values():
                require(set(stamp) == {"cpu", "wall"}, "units")
                require(all(type(v) is int and v > 0 for v in stamp.values()), "duration")
            for unit in ("wall", "cpu"):
                for outer, inner in (("catalog", "table"), ("retained", "close")):
                    require(times[outer][unit] > times[inner][unit], "nested durations")
    return len(ARMS) * len(order)


def check(doc, tier, sources, wheel):
    require(
        set(doc) == {"tier", "host", "sources", "workers", "gate", "warmup", "samples"}, "document"
    )
    require(doc["tier"] == tier, "tier")
    host = doc["host"]
    require(host["revision"] == REVISION and host["python"] == "3.12.16", "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "platform")
    require(host["model"] and len(host["cpus"]) == 1 and host["environment"] == ENV, "host")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "schedule")
    require(doc["sources"] == sources and set(sources) == set(SOURCES), "sources")
    ref = truth(tier)
    workers = doc["workers"]
    require(set(workers) == set(ARMS), "arms")
    require(len({w["pid"] for w in workers.values()}) == 4, "distinct processes")
    for name, w in workers.items():
        require(type(w["pid"]) is int and w["pid"] > 0, "pid")
        require(w["host"] == host and w["inputs"] == ref["inputs"], "worker input")
        require(
            w["versions"] == VERSIONS and digest(canonical(w["reference"])) == REFERENCE,
            "reference identity",
        )
        b = w["build"]
        if name in ("current", "copies"):
            require(b == workers["current"]["build"], "same build")
            require(w["wheel"] == wheel and set(wheel) == {"wheel", "native"}, "wheel")
            require(all(re.fullmatch("[0-9a-f]{64}", h) for h in wheel.values()), "binary")
            require(
                b
                and b["crate_version"] == "0.13.0"
                and b["profile"] == "release"
                and b["opt_level"] == "3"
                and b["target"] == "x86_64-unknown-linux-gnu"
                and b["fast_math"] is b["debug_assertions"] is False
                and b["kernel_threads"] == 1,
                "release flags",
            )
        else:
            require(w["wheel"] is b is None, "original isolation")
    return check_samples(doc)


def exercise(doc, checker):
    bad = [
        (("gate",), "wrong"),
        (("tier",), "unknown"),
        (("sources",), {}),
        (("host", "revision"), "wrong"),
        (("host", "python"), "3.11.0"),
        (("host", "schedule"), "wrong"),
        (("host", "cpus"), [0, 1]),
        (("host", "environment"), {}),
        (("workers", "current", "build", "debug_assertions"), True),
        (("workers", "current", "build", "fast_math"), True),
        (("workers", "current", "build", "profile"), "debug"),
        (("workers", "current", "build", "kernel_threads"), 2),
        (("workers", "current", "wheel"), None),
        (("workers", "current", "versions"), []),
        (("workers", "stock", "pid"), False),
        (("workers", "repeat", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "copies", "inputs"), {}),
        (("workers", "copies", "reference"), {}),
        (("workers", "repeat", "wheel"), "injected"),
        (("warmup", "current", "calls"), {}),
        (("warmup", "copies", "calls"), route("current", doc["tier"])),
        (("workers", "copies", "wheel"), None),
        (("workers", "copies", "build", "kernel_threads"), 2),
        (("warmup", "stock", "calls"), {"wrong": 1}),
        (("warmup", "repeat", "times", "catalog", "cpu"), 0),
        (("warmup", "current", "times", "retained", "wall"), True),
        (("samples", 0, "arms", "stock", "times", "close", "cpu"), 1.5),
        (("samples", 0, "arms", "repeat", "times", "table", "wall"), -1),
        (("samples", 0, "arms", "current", "times", "close", "wall"), False),
        (("samples", 0, "arms", "stock", "times", "table", "cpu"), 10**20),
        (("samples", 1, "arms", "copies", "times", "close", "cpu"), 10**20),
        (("samples", 2, "arms", "current", "times", "catalog", "wall"), 1),
        (("samples", 2, "arms", "stock", "times", "retained", "wall"), 1),
        (("samples", 3, "arms", "copies", "times"), {}),
        (("samples", 4, "arms", "repeat", "times", "retained"), {"cpu": 200}),
        (("samples", 5, "arms", "current", "calls"), route("current", doc["tier"])),
        (("samples", 6, "arms", "repeat", "calls"), {"injected": 1}),
        (("samples", 7, "arms", "copies", "rss"), 1),
        (("samples", 1, "arms", "stock", "rss"), 0),
        (("samples", 2, "arms", "current", "output"), "wrong"),
        (("samples", 3, "arms", "copies", "output"), None),
        (("samples", 4, "order"), []),
        (("samples", -1, "arms"), {}),
    ]
    for path, value in bad:
        altered = deepcopy(doc)
        node = altered
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
        try:
            checker(altered)
        except ValueError:
            continue
        raise AssertionError(f"accepted damaged record at {path}")
    return len(bad)


def verify(git):
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REVISION and pins["run"] == RUN, "identity")
    require(set(pins["records"]) == set(TASKS), "record set")
    first = read("standard")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith("docs/benchmarks/development367/"):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    total = 0
    for tier in TASKS:
        path = HERE / f"{tier}.json"
        doc = read(tier)
        require(doc["host"] == first["host"], "one machine")
        require(sha(path) == pins["records"][tier], "raw job")
        require(path.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["wheel"])

        n = checker(doc)
        failures = exercise(doc, checker)
        total += n
        print(tier, n, "timed visits,", failures, "corruptions rejected")
    require(total == 336, "all outputs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
