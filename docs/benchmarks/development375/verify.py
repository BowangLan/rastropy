"""Verify raw clocks, masks, fit types, output hashes and the complete crossover."""

import argparse
import json
import math
import re
import subprocess
from copy import deepcopy

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development375.study import (
    SOURCES,
    VERSIONS,
    accelerated,
    arms,
    orders,
    route,
    truth,
    validate_block,
)
from docs.benchmarks.development375.tasks import BATCH, HERE, MEMORY, SHEETS, TASKS, expected

REVISION = "040e7b89cf225d536b757264ea06b2617e8c58ef"
RUN = 50630775867
JOB = 156228833339
REFERENCE = "259d25e718abd7be76eebc119c0fbf658612e5cd2f28613b7a9b49a94b8f757b"


def read(tier):
    require(tier in TASKS, "unknown sample")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def hashed(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def protocol(ref, tier):
    spec = TASKS[tier]
    src = expected()
    require(ref["inputs"] == {p: src[p] for p in spec.paths}, "archive")
    pixels = ref["pixels"]
    image = pixels["data"]
    dims = image["shape"]
    dtype = image["dtype"]
    count = math.prod(dims)
    n = len(spec.paths)
    family = SHEETS.get(tier, tier)
    geometry, kind = (
        ((893, 891), ">i2")
        if family == "horse"
        else ((2048, 4096), ">f4")
        if family.startswith("hst")
        else ((2078, 2136), ">f4")
        if family.startswith("tess")
        else ((4128, 2080), "<u2")
    )
    require(dtype == kind and tuple(dims) == (() if n == 1 else (n,)) + geometry, "shape")
    require(hashed(image["sha256"]), "science image")
    mask = pixels["mask"]
    if spec.dq:
        require(
            mask and mask["dtype"] == "|b1" and mask["shape"] == dims and hashed(mask["sha256"]),
            "quality mask",
        )
    else:
        require(mask is None, "no flags")
    require(len(pixels["ranks"]) == spec.fits, "selection count")
    for rank in pixels["ranks"]:
        valid = count // spec.fits - (481126 if spec.dq else 0)
        require(rank["valid"] == valid and rank["stride"] == valid // 1000, "stride")
        if not spec.dq:
            targets = np.arange(1000, dtype="<i8") * (valid // 1000)
            require(digest(targets.tobytes()) == rank["positions"], "rank index")
        sample = rank["sample"]
        require(sample["dtype"] == dtype and sample["shape"] == [1000], "sample size")
        require(hashed(sample["sha256"]) and hashed(rank["positions"]), "selected bytes")
    answer = ref["answer"]
    sheet = tier in SHEETS
    require(set(answer) == ({"cuts", "png"} if sheet else {"cuts"}), "result")
    cuts = answer["cuts"]
    require(len(cuts) == (n if sheet else spec.fits), "fit count")
    for row in cuts:
        require(type(row) is list and len(row) == 2, "bounds")
        for v in row:
            require(set(v) == {"type", "dtype", "bits", "value"}, "scalar")
            require(v["dtype"] in (np.dtype(kind).newbyteorder("<").str, "<f8"), "return precision")
            dt = np.dtype(v["dtype"])
            require(v["type"] == dt.name and type(v["value"]) is float, "scalar type")
            require(np.asarray(v["value"], dtype=dt).tobytes().hex() == v["bits"], "endpoint bits")
        require(row[0]["value"] < row[1]["value"], "strictly ordered display range")
    if sheet:
        require(spec.each or cuts == [cuts[0]] * n, "shared cuts")
        png = answer["png"]
        h, w = ((d + 7) // 8 for d in dims[-2:])
        size = [h * ((n + 3) // 4), w * min(4, n)]
        require(png["pixels"]["shape"] == size and png["pixels"]["dtype"] == "|u1", "PNG grid")
        require(hashed(png["pixels"]["sha256"]) and hashed(png["sha256"]), "PNG bytes")
        require(0 < png["size"] < 2 * math.prod(size), "PNG file")


def check_samples(doc):
    tier = doc["tier"]
    ref = {**truth(tier), "answer": doc["answer"]}
    protocol(ref, tier)
    gate = digest(canonical(ref))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "row fields")
    order = [r["order"] for r in doc["samples"]]
    workers = arms(tier)
    require(order == orders(tier), "round order")
    require(len(order) == (40 if tier in SHEETS else 48), "round count")
    for i in range(0, len(order), len(workers)):
        validate_block(tier, order[i : i + len(workers)])
    peaks = dict.fromkeys(workers, 0)
    for i, records in enumerate([doc["warmup"], *(r["arms"] for r in doc["samples"])]):
        require(set(records) == set(workers), "workers")
        for name, row in records.items():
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
    return len(workers) * len(order)


def check(doc, tier, sources, wheel):
    require(
        set(doc) == {"answer", "tier", "host", "sources", "workers", "gate", "warmup", "samples"},
        "document",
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
    require(set(workers) == set(arms(tier)), "arms")
    require(len({w["pid"] for w in workers.values()}) == len(arms(tier)), "distinct processes")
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
        (("workers", "manual2", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "manual", "build"), {}),
        (("workers", "manual", "inputs"), {}),
        (("workers", "current", "reference"), {}),
        (("workers", "current2", "wheel"), None),
        (("workers", "stock2", "wheel"), "implanted"),
        (("workers", "current", "versions"), []),
        (("workers", "stock", "pid"), False),
        (("workers", "current", "build", "debug_assertions"), True),
        (("workers", "current", "build", "fast_math"), True),
        (("workers", "current", "build", "profile"), "debug"),
        (("workers", "current", "build", "kernel_threads"), 2),
        (("warmup", "current", "calls"), {}),
        (("warmup", "manual2", "calls"), {"unknown": 1}),
        (("warmup", "stock", "wall"), False),
        (("warmup", "current2", "cpu"), 0),
        (("samples", 1, "arms", "manual2", "output"), "wrong"),
        (("samples", 2, "arms", "current2", "wall"), 0),
        (("samples", 3, "arms", "current", "batch"), False),
        (("samples", 4, "arms", "stock", "rss"), -1),
        (("samples", 5, "arms", "stock2", "calls"), {"wrong": 1}),
        (("samples", 6, "arms", "current", "extra"), None),
        (("samples", 7, "arms", "manual", "cpu"), 1.5),
        (("samples", -1, "order"), []),
        (("samples", 0, "arms"), {}),
        (("answer", "cuts", 0, 0, "bits"), "ff"),
        (("answer", "cuts", 0, 0, "type"), "int128"),
        (("answer", "cuts", 0, 1, "value"), 0),
        (("answer", "cuts"), []),
        (("gate",), "wrong"),
        (("tier",), "unknown"),
        (("sources",), {}),
        (("host", "revision"), "wrong"),
        (("host", "python"), "3.11.0"),
        (("host", "schedule"), "wrong"),
        (("host", "cpus"), [1, 2]),
        (("host", "environment"), {}),
    ]
    if doc["tier"] in SHEETS:
        bad.extend(
            [
                (("answer", "png", "size"), -1),
                (("answer", "png", "pixels", "shape"), [1, 1]),
                (("answer", "png", "sha256"), "0" * 64),
                (("warmup", "combo", "calls"), doc["warmup"]["prior"]["calls"]),
                (("workers", "prior2", "build"), None),
                (("samples", 0, "arms", "combo2", "wall"), 1.5),
            ]
        )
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


def other_host():
    """Recover the local stock results from only the three differing bounds."""
    observed = json.loads((HERE / "other-host.json").read_bytes())
    require(observed["versions"] == VERSIONS and observed["python"] == "3.12.16", "second stack")
    require(observed["hosted_model"] == read("horse")["host"]["model"], "hosted CPU")
    require(observed["local_model"] == "AMD EPYC Processor (with IBPB)", "local CPU")
    pixels = json.loads((HERE / "reference.json").read_bytes())
    require(digest(canonical(pixels)) == observed["pixels_digest"], "second sample")
    answers = {k: read(k)["answer"] for k in TASKS}
    edits = []
    for item in observed["differences"]:
        k, i = item["task"], item["range_index"]
        require(k in MEMORY and item["endpoint"] == "upper", "cross-host endpoint")
        require(answers[k]["cuts"][i][1] == item["hosted"], "hosted limit")
        left, right = item["hosted"], item["local"]
        require(left["dtype"] == right["dtype"] == "<f8" and right["value"] > 0, "positive limit")
        distance = abs(
            int.from_bytes(bytes.fromhex(left["bits"]), "little")
            - int.from_bytes(bytes.fromhex(right["bits"]), "little")
        )
        require(item["ulps"] == distance, "ULP count")
        answers[k]["cuts"][i][1] = right
        edits.append((k, i, distance))
    require(edits == [("each24", 15, 4), ("each24", 20, 4), ("hst", 0, 1)], "changes")
    for name, key in SHEETS.items():
        cuts = answers[key]["cuts"]
        answers[name]["cuts"] = cuts if TASKS[name].each else cuts * len(TASKS[name].paths)
    for key, answer in answers.items():
        protocol({**truth(key), "answer": answer}, key)
    require(
        observed["identical"] == [k for k in TASKS if answers[k] == read(k)["answer"]],
        "matching cases",
    )
    require(digest(canonical(answers)) == observed["stock_digest"], "local results and PNGs")


def verify(git):
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(set(pins) == {"job", "run", "revision", "records", "wheel"}, "identities")
    require((pins["revision"], pins["run"], pins["job"]) == (REVISION, RUN, JOB), "provenance")
    require(set(pins["records"]) == set(TASKS), "record set")
    first = read("horse")
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "source list")
    for path, wanted in sources.items():
        if path.startswith(("docs/benchmarks/", "examples/")):
            require(sha(ROOT / path) == wanted, f"changed protocol {path}")
        if git:
            raw = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(raw) == wanted, path)
    total = jobs = fits = frames = bad = 0
    for tier, spec in TASKS.items():
        path = HERE / f"{tier}.json"
        doc = read(tier)
        require(doc["host"] == first["host"], "machine")
        require(sha(path) == pins["records"][tier], "raw record")
        require(path.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["wheel"])

        visits = checker(doc)
        rejected = exercise(doc, checker)
        n = visits * BATCH[tier]
        bad += rejected
        total += n
        fits += n * spec.fits
        if tier in SHEETS:
            jobs += n
            frames += n * len(spec.paths)
            cuts = read(SHEETS[tier])["answer"]["cuts"]
            require(
                doc["answer"]["cuts"] == (cuts if spec.each else cuts * len(spec.paths)),
                "file cuts",
            )
        print(tier, n, "invocations,", rejected, "corruptions rejected")
    require((total, jobs, fits, frames) == (11904, 2400, 31168, 28400), "complete experiment")
    require(len(MEMORY) == 12 and len(SHEETS) == 6, "case balance")
    other_host()
    print(
        total,
        "invocations,",
        jobs,
        "PNGs,",
        fits,
        "fits,",
        frames,
        "file reads,",
        bad,
        "negative checks",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
