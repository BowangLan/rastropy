"""Replay the catalog job records and reject contradictory or incomplete trial records."""

import argparse
import json
import re
import subprocess
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.study import (
    ARMS,
    BLOCKS,
    CLOCKS,
    SOURCES,
    TASKS,
    VERSIONS,
    accelerated,
    expected,
    orders,
    route,
    validate_block,
)
from docs.benchmarks.development377.tasks import CATALOGS, HERE

REVISION = "4ecf505c02f5e4b5da9e339d76dd686f79f07dd4"
RUN = 50640061415
JOB = 156262083058
REFERENCE = "bdec5c5fe0444a6e270628ecf9c656adb1525a1cfe4cedce499194948f21ab2e"


def read(tier):
    return json.loads((HERE / (tier + ".json")).read_bytes())


def protocol():
    observations = json.loads((HERE / "forms.json").read_text())
    require(observations["sites"] == sum(observations["forms"].values()) == 162, "argument forms")
    require(
        observations["notebooks"] == 62 and observations["fits_indications"]["sites"] == 46, "sites"
    )
    for filename in ("observed.jsonl", "reference.jsonl"):
        raw = (HERE / filename).read_bytes().splitlines()
        require(len(raw) == len(TASKS), "reference coverage")
        for k, b in zip(TASKS, raw, strict=True):
            obj = json.loads(b)
            require(canonical(obj) == b and list(obj) == [k], "reference encoding")
    n_rows = n_fields = n_masks = n_missing = n_measured = n_floats = n_nan = n_dirty = 0
    known = {}
    for tier, case in CATALOGS.items():
        ref = truth(tier)
        outcome = expected(tier)
        require(
            case.inputs == ref["inputs"] and case.rows == ref["sky"]["count"] == outcome["count"],
            tier,
        )
        require(len(ref["columns"]) == case.fields, "column count")
        require(
            outcome["warnings"] == dict(standard=21, medium=21, legacy=34).get(tier, 0), "warnings"
        )
        require(
            outcome["header"] == expected("standard")["header"] and outcome["bytes"] == 521280,
            "map",
        )
        for value in (
            ref["storage"],
            ref["sky"]["pixels"],
            outcome["output"],
            outcome["state"],
            outcome["messages"],
        ):
            require(re.fullmatch("[0-9a-f]{64}", value), "digest")
        require(case.header < case.start and case.start + case.nbytes <= case.size, "extent")
        known[case.filename] = case.size
        n_rows += case.rows
        n_fields += case.fields
        offset = 0
        names = set()
        for s in ref["columns"]:
            require(s["offset"] == offset and s["width"] > 0 and s["name"] not in names, "packed")
            names.add(s["name"])
            require(s["code"] in "BIJKEDALX", "column code")
            extent = case.rows * (s["sub"] or [1])[0]
            if "mask" in s:
                require(
                    re.fullmatch("[a-f0-9]{64}", s["mask"]) and 0 < s["invalid"] <= extent, "mask"
                )
                n_masks += 1
                n_missing += s["invalid"]
            else:
                require("invalid" not in s, "unexpected invalid")
            if s["code"] in "LX":
                require(re.fullmatch("[a-f0-9]{64}", s["converted"]), "converted")
            if s["code"] in "ED" and tier != "fibers":
                n_measured += 1
                n_floats += extent
                n_nan += s.get("invalid", 0)
                n_dirty += int("mask" in s)
            offset += s["width"]
        require(offset == case.stride and {case.ra, case.dec} <= names, "record layout")
    require(len(known) == 7 and sum(known.values()) == 5598901440, "input bytes")
    require(
        (n_rows, n_fields, n_masks, n_missing) == (8559114, 560, 33, 2026417), "survey coverage"
    )
    require(
        (n_measured, n_floats, n_dirty, n_nan) == (310, 494412736, 22, 84243), "floating coverage"
    )


def check_samples(doc):
    tier = doc["tier"]
    gate = digest(canonical(expected(tier)))
    require(doc["gate"] == gate, "reference")
    require(all(set(r) == {"order", "arms"} for r in doc["samples"]), "sample fields")
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(tier) and len(order) == len(ARMS) * BLOCKS[tier], "order")
    for i in range(0, len(order), len(ARMS)):
        validate_block(order[i : i + len(ARMS)])
    peaks = dict.fromkeys(ARMS, 0)
    for i, arms in enumerate([doc["warmup"], *(r["arms"] for r in doc["samples"])]):
        require(set(arms) == set(ARMS), "workers")
        for name, row in arms.items():
            require(set(row) == {"cpu", "wall", "calls", "rss", "output"}, "visit fields")
            require(row["output"] == gate, "drift")
            require(
                canonical(row["calls"]) == canonical({} if i else route(name, tier)), "dispatch"
            )
            rss = row["rss"]
            require(type(rss) is int and rss > 0 and rss >= peaks[name], "RSS")
            peaks[name] = rss
            for unit in ("wall", "cpu"):
                times = row[unit]
                require(type(times) is dict and set(times) == set(CLOCKS), "measurements")
                require(all(type(t) is int and t > 0 for t in times.values()), "duration")
                require(times["map"] > times["read"], "nested clocks")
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
    require(len({w["pid"] for w in workers.values()}) == len(ARMS), "distinct processes")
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
        (("host", "cpus"), [False]),
        (("host", "cpus"), [0, 1]),
        (("host", "environment"), {}),
        (("host", "revision"), ""),
        (("host", "schedule"), "wrong"),
        (("host", "python"), "3.11"),
        (("sources",), {}),
        (("samples", 0, "order"), list(reversed(doc["samples"][0]["order"]))),
        (("samples", 0, "arms"), {}),
        (("samples",), doc["samples"][:-1]),
        (("workers", "stock2", "pid"), doc["workers"]["stock"]["pid"]),
        (("workers", "stock2", "wheel"), "unexpected"),
        (("workers", "current", "build", "debug_assertions"), True),
        (("workers", "current", "build", "fast_math"), True),
        (("workers", "prior", "build", "kernel_threads"), 2),
        (("workers", "prior2", "build", "target"), "aarch64"),
        (("warmup", "current2", "cpu", "read"), 0),
        (("samples", 1, "arms", "prior", "extra"), 0),
    ]
    for arm in ARMS:
        bad.extend(
            [
                (("workers", arm, "inputs"), {}),
                (("workers", arm, "reference"), {}),
                (("workers", arm, "pid"), True),
                (("workers", arm, "versions"), []),
                (("workers", arm, "wheel"), None if accelerated(arm) else {}),
                (("warmup", arm, "output"), None),
                (("warmup", arm, "calls"), {} if route(arm, doc["tier"]) else {"injected": 1}),
                (("samples", 0, "arms", arm, "calls"), {"wrong": 1}),
                (("samples", 1, "arms", arm, "rss"), 1),
                (("samples", -1, "arms", arm, "output"), "wrong"),
            ]
        )
        for unit in ("wall", "cpu"):
            bad.extend(
                [
                    (("samples", 3, "arms", arm, unit), {}),
                    (
                        ("samples", 4, "arms", arm, unit, "map"),
                        doc["samples"][4]["arms"][arm][unit]["read"],
                    ),
                    (("samples", 6, "arms", arm, unit, "map"), 1.5),
                    (("samples", -1, "arms", arm, unit, "read"), False),
                    (("samples", 2, "arms", arm, unit, "read"), 0),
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
        raise AssertionError(f"accepted damage at {path}")
    return len(bad)


def verify(git=False):
    protocol()
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(set(pins) == {"job", "run", "revision", "records", "wheel"}, "pins")
    require((pins["job"], pins["run"], pins["revision"]) == (JOB, RUN, REVISION), "run")
    require(set(pins["records"]) == set(TASKS), "tasks")
    first = read(TASKS[0])
    sources = first["sources"]
    require(set(sources) == set(SOURCES), "sources")
    for path, value in sources.items():
        if path.startswith("docs/benchmarks/"):
            require(sha(ROOT / path) == value, f"protocol {path}")
        if git:
            block = subprocess.check_output(["git", "show", f"{REVISION}:{path}"], cwd=ROOT)
            require(digest(block) == value, f"Git source {path}")
    invocations = failed = 0
    for tier in TASKS:
        file = HERE / f"{tier}.json"
        doc = read(tier)
        require(doc["host"] == first["host"], "single host")
        require(sha(file) == pins["records"][tier], "file")
        require(file.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(obj, tier=tier):
            return check(obj, tier, sources, pins["wheel"])

        n = checker(doc)
        failed += exercise(doc, checker)
        print(tier, n, "timed maps verified")
        invocations += n
    require(invocations == 1548 and failed == 1120, "all timed visits and controls")
    print(
        invocations, "timed visits,", invocations * 2, "nested times,", failed, "mutations rejected"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
