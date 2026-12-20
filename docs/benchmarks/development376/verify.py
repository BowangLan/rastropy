"""Replay the unsigned image comparison and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development374.study import truth as original
from docs.benchmarks.development376.study import (
    ARMS,
    BLOCKS,
    SOURCES,
    VERSIONS,
    accelerated,
    orders,
    route,
    truth,
)
from docs.benchmarks.development376.tasks import BATCH, CALLS, FILES, HERE, TASKS, expected

REVISION = "a339ff9b4547a8161d901b353965a726bde5d6d6"
RUN = 50634414429
JOB = 156240324681
REPEAT_JOB = 156264100279
RUNS = {"primary": (RUN, JOB), "second": (None, None), "repeat": (RUN, REPEAT_JOB)}
REFERENCE = "fa1a88d18dc8fe34ebcb753ea2840f8116bec2052edb930e6351a2ae98d5b657"


def directory(run):
    require(run in RUNS, "unknown measurement")
    return HERE if run == "primary" else HERE / run


def read(tier, run="primary"):
    require(tier in TASKS, "unknown sample")
    folder = directory(run)
    return json.loads((folder / f"{tier}.json").read_bytes())


def protocol():
    doc = json.loads((HERE / "reference.json").read_bytes())
    answers = doc["answers"]
    require(set(answers) == set(TASKS), "task coverage")
    require(doc["inputs"] == expected(), "input manifest")
    require(sum(a["bytes"] for a in expected().values()) == 467452800, "input length")
    for task in ("m13", "stack", "jwst_five"):
        require(answers[task] == original(task)["answer"], "earlier reference")
    require(answers["jwst_five"][2::5] == answers["jwst"], "all quality planes")
    require(answers["bias6"] == answers["all24"][:6], "six biases")
    require(answers["vv124"] == [answers["all24"][13]], "VV124")
    require(answers["flags"] == [1209] * 9 + [1246] * 3 + [1209] * 3, "DQ subset")
    require(answers["stack"]["bytes"] == 11586240, "sum export")
    require(answers["mean6"]["bytes"] == 68693760, "mean export")
    for name in ("stack", "mean6"):
        require(re.fullmatch("[0-9a-f]{64}", answers[name]["sha256"]), "FITS result")
    require(len(answers["qc24"]) == 24, "exposures")
    for low, high, avg in answers["qc24"]:
        require(0 <= low <= avg <= high == 65535, "frame levels")
    for name, shape, dtype, n in (
        ("m13", [1040, 1392], "<u2", 26),
        ("jwst", [64, 2048], "<u4", 11),
        ("bias6", [4128, 2080], "<u2", 0),
        ("all24", [4128, 2080], "<u2", 0),
    ):
        frames = answers[name]
        require(len(frames) == FILES[name] and frames == answers[name + "_copy"], "read modes")
        for i, a in enumerate(frames):
            require(a["shape"] == shape and a["dtype"] == dtype and a["storage"] is None, "layout")
            require(re.fullmatch("[0-9a-f]{64}", a["sha256"]), "frame contents")
            if n:
                h = answers[name + "_headers"][i]
                require(h == dict(a, cards=n, header=h["header"]), "header mode")
                require(re.fullmatch("[0-9a-f]{64}", h["header"]), "header image")


def check_samples(doc):
    tier = doc["tier"]
    ref = truth(tier)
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
    require(type(host["cpus"][0]) is int and host["cpus"][0] >= 0, "affinity")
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
        (("workers", "plain", "wheel"), None),
        (("workers", "plain2", "pid"), doc["workers"]["current"]["pid"]),
        (("workers", "plain2", "build"), {}),
        (("workers", "plain", "inputs"), {}),
        (("warmup", "plain", "calls"), {}),
        (("warmup", "plain2", "calls"), {"unexpected": 1}),
        (("samples", 47, "arms", "plain2", "wall"), 0),
        (("samples", 46, "arms", "plain", "batch"), False),
        (("samples", 47, "arms", "stock", "rss"), -1),
        (("samples", 46, "arms", "stock2", "output"), "wrong"),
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
        (("host", "cpus"), [True]),
        (("samples", -1, "arms", "current", "rss"), False),
        (("workers", "plain2", "versions"), ["7.2.4", "2.4.6"]),
        (("samples", 0, "arms", "prior", "batch"), 0),
        (("samples", 1, "arms", "plain2", "calls"), {"modified": 1}),
        (("warmup", "current2", "output"), "wrong"),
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
    protocol()
    first = read("m13")
    require(first["host"]["model"] != read("m13", "second")["host"]["model"], "different hosts")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith("docs/benchmarks/"):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    for run in RUNS:
        verify_run(run, sources)
    for tier in TASKS:
        docs = [read(tier, run) for run in RUNS]
        require(len({d["gate"] for d in docs}) == 1, "changed outputs")
        require(len({digest(canonical(d["samples"])) for d in docs}) == len(RUNS), "copied run")


def verify_run(run, sources):
    folder = directory(run)
    pins = json.loads((folder / "pins.json").read_bytes())
    require(set(pins) == {"job", "run", "revision", "records", "wheel"}, "record identities")
    expected_job = RUNS[run]
    require((pins["run"], pins["job"]) == expected_job and pins["revision"] == REVISION, "identity")
    require(set(pins["records"]) == set(TASKS), "record set")
    first = read("m13", run)
    total = invocations = planes = failures = 0
    for tier in TASKS:
        path = folder / f"{tier}.json"
        doc = read(tier, run)
        require(doc["host"] == first["host"], "one machine")
        require(sha(path) == pins["records"][tier], "raw job")
        require(path.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["wheel"])

        n = checker(doc)
        failures += exercise(doc, checker)
        total += n
        invocations += n * BATCH[tier]
        planes += n * BATCH[tier] * CALLS[tier]
        print(tier, n, "visits verified")
    require((total, invocations, planes) == (6144, 7680, 100608), "all outputs")
    print(
        invocations,
        "timed invocations,",
        planes,
        "requested planes,",
        failures,
        "corruptions rejected",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
