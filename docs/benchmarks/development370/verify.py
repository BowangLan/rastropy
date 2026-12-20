"""Replay the FITS header design and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development370 import inputs
from docs.benchmarks.development370.study import (
    ARMS,
    BATCH,
    BLOCKS,
    HERE,
    SOURCES,
    TASKS,
    VERSIONS,
    accelerated,
    orders,
    route,
    truth,
)

REVISION = "3f769106ff29aa28e45a9f6fc4bf229b14418da1"
RUN = 50613718422
JOB = 156178165283
REFERENCE = "76af9d08e2149143e713e5567941c1fb173dd00d68618bbc335249a864afb8e9"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    require(
        ref["inputs"]
        == dict(
            count=29,
            bytes=5268703680,
            manifest=inputs.INDEX,
            prefixes="3e66c8aaad491ce6aed5d033a443fd0c6cf0ac9562a68c70432a2816a59a2788",
        ),
        "input list",
    )
    names = inputs.names(tier)
    answer = ref["answer"]
    require(
        sum(json.loads((HERE / "reference.json").read_bytes())["header_bytes"].values()) == 855360,
        "padded bytes",
    )
    if tier in inputs.CASES:
        total = dict(jwst=4275, hst=3864, legacy=512, sdss=589)
        require(len(answer) == len(names) == inputs.SIZES[tier], "headers")
        require(sum(h["cards"] for pair in answer for h in pair) == total[tier], "cards")
        for primary, ext in answer:
            require(primary["parsed"] == [["EXTEND", True, "T"]], "primary state")
            parsed = [] if tier == "jwst" else [["XTENSION", "BINTABLE", "'BINTABLE'"]]
            require(ext["parsed"] == parsed, "extension state")
            require(
                all(re.fullmatch("[a-f0-9]{64}", h["raw"]) for h in (primary, ext)), "card images"
            )
    elif tier == "cos":
        require(len(names) == 2 and len(answer) == 8, "COS inventory")
        require(
            [r[1].lower() + "_rawtag_a.fits" for r in answer] == list(inputs.names("hst")),
            "exposures",
        )
        require(
            [r[0].lower() + "_asn.fits" for r in answer] == [n for n in names for _ in range(4)],
            "members",
        )
        require([r[2] for r in answer] == [0, 1404, 1404, 2923, 1653, 1334, 1334, 2783], "times")
        require(
            [r[3:] for r in answer] == [[1280, i] for i in range(1, 5)] * 2, "wavelength and offset"
        )
    else:
        require(tier == "schema" and len(names) == len(answer) == 4, "catalogs")
        require(
            [(n, w, len(s)) for n, w, s in answer]
            == [(2014996, 55, 14), (2014996, 449, 115), (1440615, 1723, 97), (750414, 2290, 183)],
            "row layouts",
        )
        require(all(k and f for _, _, s in answer for k, f in s), "names and formats")


def check_samples(doc):
    tier = doc["tier"]
    ref = truth(tier)
    protocol(ref, tier)
    gate = digest(canonical(ref))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "row fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    require(len(order) == 8 * BLOCKS == 48, "round count")
    for i in range(0, len(order), 8):
        block = order[i : i + 8]
        require(all(Counter(row) == Counter(ARMS) for row in block), "complete rounds")
        require(all(Counter(x) == Counter(ARMS) for x in zip(*block, strict=True)), "positions")
        adjacent = Counter(pair for row in block for pair in pairwise(row))
        require(adjacent == Counter(permutations(ARMS, 2)), "neighbors")
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(r["arms"] for r in doc["samples"])]):
        require(set(arms) == set(ARMS), "workers")
        for name, row in arms.items():
            require(set(row) == {"cpu", "wall", "batch", "calls", "rss", "output"}, "visit fields")
            require(row["output"] == gate, "drift")
            require(
                canonical(row["calls"]) == canonical({} if i else route(name, tier)), "dispatch"
            )
            rss = row["rss"]
            require(type(rss) is int and rss > 0 and rss >= peaks[name], "RSS")
            peaks[name] = rss
            require(type(row["batch"]) is int and row["batch"] == BATCH[tier], "invocations")
            for unit in ("wall", "cpu"):
                require(type(row[unit]) is int and row[unit] > 0, "duration")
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
    require(len({w["pid"] for w in workers.values()}) == 8, "distinct processes")
    for name, w in workers.items():
        require(
            set(w) == {"pid", "host", "inputs", "reference", "versions", "wheel", "build"},
            "identity fields",
        )
        require(type(w["pid"]) is int and w["pid"] > 0, "pid")
        require(w["host"] == host and w["inputs"] == ref["inputs"], "worker input")
        require(
            w["versions"] == VERSIONS and digest(canonical(w["reference"])) == REFERENCE,
            "reference identity",
        )
        b = w["build"]
        if accelerated(name):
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
        (("workers", "stock2", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "prior", "inputs"), {}),
        (("workers", "prior", "reference"), {}),
        (("workers", "stock2", "wheel"), "injected"),
        (("warmup", "current", "calls"), {}),
        (("warmup", "prior2", "calls"), {}),
        (("workers", "prior", "wheel"), None),
        (("workers", "prior", "build", "kernel_threads"), 2),
        (("warmup", "stock", "calls"), {"wrong": 1}),
        (("warmup", "stock2", "cpu"), 0),
        (("warmup", "current", "wall"), True),
        (("samples", 0, "arms", "once", "cpu"), 1.5),
        (("samples", 0, "arms", "stock", "wall"), -1),
        (("samples", 3, "arms", "current", "wall"), False),
        (("samples", 3, "arms", "prior2", "extra"), 0),
        (("samples", 7, "arms", "once2", "batch"), True),
        (("samples", 4, "arms", "stock2", "batch"), BATCH[doc["tier"]] + 1),
        (("warmup", "stock2", "batch"), 0),
        (("workers", "once", "build"), {}),
        (("workers", "current2", "wheel"), {}),
        (("workers", "prior2", "reference"), {}),
        (("workers", "current2", "inputs"), {}),
        (("workers", "prior2", "host"), {}),
        (("workers", "once2", "versions"), []),
        (("samples", 2, "arms", "current2", "calls"), {"fake": True}),
        (("samples", 5, "arms", "current", "calls"), route("current", doc["tier"])),
        (("samples", 6, "arms", "stock2", "calls"), {"injected": 1}),
        (("samples", 7, "arms", "prior", "rss"), 1),
        (("samples", 1, "arms", "stock", "rss"), 0),
        (("samples", 2, "arms", "current", "output"), "wrong"),
        (("samples", 3, "arms", "prior", "output"), None),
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
    require(set(pins) == {"job", "run", "revision", "records", "wheel"}, "record identities")
    require((pins["revision"], pins["run"], pins["job"]) == (REVISION, RUN, JOB), "identity")
    require(set(pins["records"]) == set(TASKS), "record set")
    first = read("jwst")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith("docs/benchmarks/development370/"):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    total = invocations = 0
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
        invocations += n * BATCH[tier]
        print(tier, n, "timed visits,", failures, "corruptions rejected")
    require(total == 2304 and invocations == 3840, "all outputs")
    print(invocations, "timed invocations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
