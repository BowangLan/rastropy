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
from docs.benchmarks.development373.study import (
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
from docs.benchmarks.development373.tasks import CALLS, GROUPS

REVISION = "6f02c621f646d20d7920876dedd02d71e6ad3501"
RUN = 50621762339
JOB = 156200798918
REFERENCE = "fa1a88d18dc8fe34ebcb753ea2840f8116bec2052edb930e6351a2ae98d5b657"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def protocol(ref, tier):
    require(
        ref["inputs"]
        == dict(
            count=33,
            bytes=591379200,
            manifest=inputs.INDEX,
            prefixes="4ed10c33e30e10ecf90b2d1e4f2fe82b2151021adbddbab46dcbf000de76d8b7",
        ),
        "input files",
    )
    spec = inputs.files()
    full = json.loads((HERE / "reference.json").read_bytes())["answers"]
    require(set(full) == set(TASKS), "all tasks")
    answer = ref["answer"]
    require(answer == full[tier], "task answer")
    if tier == "flags":
        require(answer == [0, 6349], "detector flags")
        return
    if tier in ("stack", "crop"):
        require(
            set(answer) == {"bytes", "sha256"} and re.fullmatch("[a-f0-9]{64}", answer["sha256"]),
            "export",
        )
        shape = (1040, 1392, 8) if tier == "stack" else (10, 64, 64, 4)
        n = 1
        for v in shape:
            n *= v
        require(answer["bytes"] == 2880 * (1 + (n + 2879) // 2880), "export size")
        return
    group = GROUPS[tier]
    files = (inputs.WFC, inputs.WFC) if tier == "chips" else inputs.names(group)
    require(len(files) == len(answer) == CALLS[tier], "planes")
    sizes = {
        "horse": [(893, 891, 14400)],
        "hst": [(1024, 1024, 34560), (2048, 4096, 48960)],
        "chips": [(2048, 4096, 48960), (2048, 4096, 83969280)],
        "tess": [(2078, 2136, 20160)] * 10,
        "jwst": [(64, 2048, 25920)] * 15,
        "m13": [(1040, 1392, 0)] * 5,
    }
    kind = sizes["chips" if tier == "chips" else group]
    for i, (name, record, (h, w, off)) in enumerate(zip(files, answer, kind, strict=True)):
        dtype = {"horse": ">i2", "m13": "<u2"}.get(group, ">f4")
        size = spec[name]["bytes"]
        copied = tier in ("tess_copy", "m13")
        storage = None if copied else [off, size]
        require(record["shape"] == [h, w] and record["dtype"] == dtype, "image")
        require(
            record["storage"] == storage
            and off % 2880 == 0
            and off + h * w * int(dtype[-1]) <= size,
            "array bounds",
        )
        require(re.fullmatch("[a-f0-9]{64}", record["sha256"]), "pixels")
        fields = {"shape", "dtype", "storage", "sha256"}
        if tier.endswith("_headers"):
            fields |= {"header", "cards"}
            require(
                re.fullmatch("[a-f0-9]{64}", record["header"])
                and record["cards"] == {"jwst": 60, "tess": 183}[group],
                "editable header",
            )
        require(set(record) == fields, "return form")
        if group != tier:
            base = full[group][i]
            require(
                all(record[k] == base[k] for k in ("shape", "dtype", "sha256")), "equivalent pixels"
            )
            if not copied:
                require(storage == base["storage"], "same data offset")
    if tier == "chips":
        require(answer[0] == full["hst"][1], "first chip")
        require(answer[1]["sha256"] != answer[0]["sha256"], "separate detectors")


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
    first = read("horse")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith("docs/benchmarks/development373/"):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    total = invocations = calls = 0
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
        calls += n * BATCH[tier] * CALLS[tier]
        print(tier, n, "timed visits,", failures, "corruptions rejected")
    require(total == 4320 and invocations == 5760 and calls == 35136, "all outputs")
    print(invocations, "timed invocations,", calls, "getdata calls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
