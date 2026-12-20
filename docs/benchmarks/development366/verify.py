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
from docs.benchmarks.development357.run import INPUTS
from docs.benchmarks.development366.study import (
    ARMS,
    CLOCKS,
    HERE,
    METHODS,
    SOURCES,
    TASKS,
    TRIALS,
    VERSIONS,
    orders,
    route,
    truth,
)

REVISION = "d622a4c5cda5bdbbf7ef3ff258113ca491698cbe"
RUN = 50599140839
REFERENCE = "48f7d6b2bd7c66afdb933619e4180b744bd545e3bdadfa95fff0a6129f604774"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    case = TRIALS[tier]
    name, size, checksum, rows, *_ = INPUTS[case.source]
    require(
        ref["inputs"] == dict(name=name + ".fits", bytes=size, sha256=checksum, rows=rows),
        "file id",
    )
    require(0 < ref["distinct"] <= ref["sample"]["count"] == case.rows, "count")
    require(set(ref["neval"]) == set(ref["outputs"]) == set(METHODS), "methods")
    for counts in ref["neval"].values():
        require(set(counts) <= {"21", "63"} and sum(counts.values()) == case.rows, "panels")
    if tier == "pipeline":
        visual = truth("visual")["sample"]
        require(visual["spectra"] == ref["sample"]["spectra"], "same DR12 spectra")
        require(visual["redshifts"] != ref["sample"]["redshifts"], "distinct redshifts")
    require(
        ref["fits"]["bytes"] % 2880 == 0 and ref["fits"]["bytes"] >= 52 * case.rows, "FITS size"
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
            require(set(row) == {"times", "calls", "rss", "arguments", "output"}, "visit fields")
            require(row["output"] == gate, "drift")
            require(canonical(row["calls"]) == canonical({} if i else route(name)), "dispatch")
            count = ref["distinct"] if name == "unique" else TRIALS[tier].rows
            require(type(row["arguments"]) is int and row["arguments"] == count, "method size")
            rss = row["rss"]
            require(type(rss) is int and rss > 0 and rss >= peaks[name], "RSS")
            peaks[name] = rss
            times = row["times"]
            require(set(times) == set(CLOCKS), "clocks")
            for stamp in times.values():
                require(set(stamp) == {"cpu", "wall"}, "units")
                require(all(type(v) is int and v > 0 for v in stamp.values()), "duration")
            for unit in ("wall", "cpu"):
                require(
                    times["job"][unit]
                    > times["calculate"][unit]
                    > sum(times[k][unit] for k in METHODS),
                    "nested durations",
                )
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
        if name == "current":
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
        (("workers", "unique", "inputs"), {}),
        (("workers", "unique", "reference"), {}),
        (("workers", "repeat", "wheel"), "injected"),
        (("warmup", "current", "calls"), {}),
        (("warmup", "unique", "calls"), route("current")),
        (("warmup", "current", "arguments"), truth(doc["tier"])["distinct"]),
        (("warmup", "unique", "arguments"), TRIALS[doc["tier"]].rows),
        (("warmup", "repeat", "times", "calculate", "cpu"), 0),
        (("warmup", "current", "times", "job", "wall"), True),
        (("samples", 0, "arms", "stock", "times", "comoving_distance", "cpu"), 1.5),
        (("samples", 0, "arms", "repeat", "times", "absorption_distance", "wall"), -1),
        (("samples", 0, "arms", "current", "times", "lookback_time", "wall"), False),
        (("samples", 0, "arms", "stock", "times", "calculate", "cpu"), 10**20),
        (("samples", 1, "arms", "unique", "times", "absorption_distance", "cpu"), 10**20),
        (("samples", 2, "arms", "current", "times", "job", "wall"), 1),
        (("samples", 2, "arms", "stock", "times", "calculate", "wall"), 1),
        (("samples", 3, "arms", "unique", "times"), {}),
        (("samples", 4, "arms", "repeat", "times", "job"), {"cpu": 200}),
        (("samples", 5, "arms", "current", "calls"), route("current")),
        (("samples", 6, "arms", "repeat", "calls"), {"injected": 1}),
        (("samples", 7, "arms", "unique", "rss"), 1),
        (("samples", 1, "arms", "stock", "arguments"), 0),
        (("samples", 2, "arms", "current", "output"), "wrong"),
        (("samples", 3, "arms", "unique", "output"), None),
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
        if path.startswith("docs/benchmarks/development366/"):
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
    require(total == 304, "all outputs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
