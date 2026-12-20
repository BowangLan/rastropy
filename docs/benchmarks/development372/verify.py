"""Replay the FITS summary design and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development372 import inputs
from docs.benchmarks.development372.study import (
    ARMS,
    BATCH,
    BLOCKS,
    GROUPS,
    HERE,
    SOURCES,
    TASKS,
    VERSIONS,
    accelerated,
    orders,
    route,
    truth,
)

REVISION = "48066e8d774297bb5fa2544373778aaea3d7aa64"
RUN = 50617917579
JOB = 156188782768
REFERENCE = "fa1a88d18dc8fe34ebcb753ea2840f8116bec2052edb930e6351a2ae98d5b657"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    require(
        ref["inputs"]
        == dict(
            count=56,
            bytes=5631621120,
            manifest=inputs.original.INDEX,
            extra=inputs.EXTRA,
            hdus=222,
            header_bytes=1909440,
            headers="a760b2b1d215d44bd850bd6ca78c1d5629512ae8393ec6d06318a86ef360957d",
        ),
        "input files",
    )
    sizes = dict(
        hst=(10, 28, 4178, 2719),
        jwst=(15, 105, 5025, 8670),
        kepler=(17, 51, 4527, 5780),
        tess=(10, 30, 3960, 3230),
        legacy=(2, 4, 512, 824),
        sdss=(2, 4, 589, 1307),
        all=(56, 222, 18791, 22530),
    )
    catalog = json.loads((HERE / "reference.json").read_bytes())["rows"]
    group = GROUPS[tier]
    rows = {name: catalog[name] for name in inputs.names(group)}
    entries = [r for file in rows.values() for r in file]
    report = inputs.text(rows)
    require(
        (len(rows), len(entries), sum(r[4] for r in entries), len(report)) == sizes[group],
        "workload",
    )
    for collection in rows.values():
        require(collection and collection[0][3] == "PrimaryHDU", "primary")
        for i, row in enumerate(collection):
            idx, name, ver, kind, cards, shape, fmt, extra = row
            require(i == idx and type(idx) is int and type(ver) is int and ver > 0, "index/version")
            require(type(name) is str and type(fmt) is str and extra == "", "text fields")
            require(type(cards) is int and 0 < cards < 576, "logical length")
            if kind == "BinTableHDU":
                require(i > 0 and re.fullmatch(r"\d+R x [1-9]\d*C", shape), "table dimensions")
                cols = int(shape.split(" x ")[1][:-1])
                require(
                    fmt.startswith("[")
                    and fmt.endswith("]")
                    and len(fmt[1:-1].split(", ")) == cols,
                    "formats",
                )
            else:
                require(kind == ("ImageHDU" if i else "PrimaryHDU"), "type")
                require(
                    type(shape) is list
                    and len(shape) <= 4
                    and all(type(n) is int and n > 0 for n in shape),
                    "axes",
                )
                require(bool(shape) == bool(fmt), "image format")
    if tier == "save":
        require(
            Counter(r[3] for r in entries) == dict(PrimaryHDU=56, ImageHDU=112, BinTableHDU=54),
            "classes",
        )
        require(
            digest(report.encode("ascii"))
            == "9e43f12549723bb60cf16ff96318249617939bee4c51e9c7b049512e066e8fce",
            "report bytes",
        )
    want = list(rows.values()) if tier.startswith("rows_") else report
    require(canonical(ref["answer"]) == canonical(want), "return")


def check_samples(doc):
    tier = doc["tier"]
    ref = truth(tier)
    protocol(ref, tier)
    gate = digest(canonical(ref))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "row fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    require(len(order) == 6 * BLOCKS == 48, "round count")
    for i in range(0, len(order), 6):
        block = order[i : i + 6]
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
    require(len({w["pid"] for w in workers.values()}) == 6, "distinct processes")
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
        (("samples", 0, "arms", "stock", "cpu"), 1.5),
        (("samples", 0, "arms", "stock", "wall"), -1),
        (("samples", 3, "arms", "current", "wall"), False),
        (("samples", 3, "arms", "prior2", "extra"), 0),
        (("samples", 7, "arms", "current2", "batch"), True),
        (("samples", 4, "arms", "stock2", "batch"), BATCH[doc["tier"]] + 1),
        (("warmup", "stock2", "batch"), 0),
        (("workers", "stock", "build"), {}),
        (("workers", "current2", "wheel"), {}),
        (("workers", "prior2", "reference"), {}),
        (("workers", "current2", "inputs"), {}),
        (("workers", "prior2", "host"), {}),
        (("workers", "current2", "versions"), []),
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
    first = read("display_hst")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith("docs/benchmarks/development372/"):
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
    require(total == 3744 and invocations == 6048, "all outputs")
    print(invocations, "timed invocations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
