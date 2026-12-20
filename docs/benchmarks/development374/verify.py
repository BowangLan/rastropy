"""Replay the image design and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development373 import inputs
from docs.benchmarks.development373.study import truth as original
from docs.benchmarks.development373.verify import protocol as previous
from docs.benchmarks.development374.study import (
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
    separate,
    truth,
)
from docs.benchmarks.development374.tasks import CALLS, FILES, REGIONS
from docs.benchmarks.development374.tasks import TASKS as SPEC

REVISION = "cca6ec303b5d3ecdd47054d07f867461a6f03b2f"
RUN = 50626176609
JOB = 156214502193
REFERENCE = "fa1a88d18dc8fe34ebcb753ea2840f8116bec2052edb930e6351a2ae98d5b657"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    answers = json.loads((HERE / "reference.json").read_bytes())["answers"]
    require(set(answers) == set(TASKS), "task coverage")
    require(ref["answer"] == answers[tier], "task answer")
    if tier not in REGIONS or tier == "chips":
        require(ref == original(tier), "one-image or two-chip reference")
        previous(ref, tier)
        return

    # A single ordered list for the superset fixes all of its subset projections.
    require(ref["inputs"] == original("chips")["inputs"], "inputs")
    if tier == "wfc":
        group = "chips"
        offsets = (48960, 33609600, 67170240, 83969280, 117529920, 151090560)
        dtypes = (">f4", ">f4", ">i2") * 2
        dims = [2048, 4096]
        require(answers["wfc"][::3] == answers["chips"], "both WFC science images")
    else:
        group = "jwst"
        offsets = (25920, 555840, 1085760, 1615680, 2145600)
        dtypes = (">f4", ">f4", "<u4", ">f4", ">f4")
        dims = [64, 2048]
        all_jwst = answers["jwst_five"]
        require(all_jwst[::5] == answers["jwst_first"], "science images")
        require(
            answers["jwst_pair"] == [a for i, a in enumerate(all_jwst) if i % 5 < 2],
            "science and error",
        )
    spec = SPEC[tier]
    n = len(spec.indices)
    require(group == spec.group and spec.indices == tuple(range(1, n + 1)), "plane order")
    files = inputs.names(group)
    require(len(files) == FILES[tier], "complete file set")
    require(len(ref["answer"]) == CALLS[tier] == len(files) * n, "plane count")
    manifest = inputs.files()
    for i, name in enumerate(files):
        size = manifest[name]["bytes"]
        end = 0
        for j, plane in enumerate(ref["answer"][i * n : (i + 1) * n]):
            offset = offsets[j]
            dtype = dtypes[j]
            storage = None if dtype == "<u4" else [offset, size]
            require(set(plane) == {"dtype", "shape", "storage", "sha256"}, "image fields")
            require(plane["storage"] == storage and plane["shape"] == dims, "image layout")
            require(plane["dtype"] == dtype, "pixel representation")
            require(re.fullmatch("[0-9a-f]{64}", plane["sha256"]), "pixel contents")
            stop = offset + dims[0] * dims[1] * int(dtype[-1])
            require(end + 2880 <= offset < stop <= size and offset % 2880 == 0, "pixel span")
            end = stop


def check_samples(doc):
    tier = doc["tier"]
    ref = truth(tier)
    protocol(ref, tier)
    gate = digest(canonical(ref))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "row fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier), "round order")
    require(len(order) == 10 * BLOCKS == 50, "round count")
    for i in range(0, len(order), 10):
        block = order[i : i + 10]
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
    require(len({w["pid"] for w in workers.values()}) == 10, "distinct processes")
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
        (("workers", "direct", "wheel"), None),
        (("workers", "direct2", "pid"), doc["workers"]["current"]["pid"]),
        (("workers", "single2", "build"), {}),
        (("workers", "single", "inputs"), {}),
        (("warmup", "direct", "calls"), {}),
        (("warmup", "single2", "calls"), {"unexpected": 1}),
        (("samples", 49, "arms", "direct2", "wall"), 0),
        (("samples", 48, "arms", "direct", "batch"), False),
        (("samples", 47, "arms", "single", "rss"), -1),
        (("samples", 46, "arms", "single2", "output"), "wrong"),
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
    first = read("horse")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith(("docs/benchmarks/development373/", "docs/benchmarks/development374/")):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    total = invocations = planes = opens = separate_calls = 0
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
        planes += n * BATCH[tier] * CALLS[tier]
        for name in ARMS:
            count = len(doc["samples"]) * BATCH[tier]
            if separate(name):
                separate_calls += count * CALLS[tier]
            else:
                opens += count * FILES[tier]
        print(tier, n, "timed visits,", failures, "corruptions rejected")
    require((total, invocations, planes) == (7500, 10000, 105000), "all outputs")
    require((opens, separate_calls) == (36900, 42000), "work per call")
    print(
        invocations,
        "timed invocations,",
        opens,
        "opens,",
        separate_calls,
        "getdata calls,",
        planes,
        "requested planes",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
