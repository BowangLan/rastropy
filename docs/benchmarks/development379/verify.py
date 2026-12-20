"""Replay the three Quantity modes. The initial reference is recorded before timing."""

import argparse
import json
import re
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development379.study import (
    ARMS,
    BLOCKS,
    PACKAGE,
    SOURCES,
    VERSIONS,
    accelerated,
    expected,
    orders,
    route,
    validate_block,
)
from docs.benchmarks.development379.tasks import BIG, CASES, DR12, HERE, SITES, TASKS, identity
from docs.benchmarks.record_checks import git_sources

REVISION = "9bd88c8d055bc0ef8c351b8ce9bf310949735225"
RUN = 50655843192
JOB = 156307471059
REFERENCE = "c5a0450fa2aa005012171accdc94e3425597170b62f841c4ea587e8822651584"


def read(tier):
    require(tier in TASKS, "tier")
    return json.loads((HERE / (tier + ".json")).read_bytes())


def manifest(tier):
    group = CASES[tier].group
    if group == "dr12":
        return {DR12.filename: DR12.inputs}
    return identity(HERE, "sites")


def protocol():
    require(len(TASKS) == 13 and len(SOURCES) == 27 and len(PACKAGE) == 302, "coverage")
    require(len(json.loads(SITES.read_bytes())["packages"]) == 498, "sites")
    for tier in TASKS:
        baseline = expected(tier)
        require(baseline["warnings"] == [] and baseline["stdout"] == "", "quiet constructor")
        require(baseline["count"] == (1 if tier in BIG else CASES[tier].size), "objects")
        require(re.fullmatch("[0-9a-f]{64}", baseline["data"]), "complete digest")


def verify_sources(sources, git):
    require(set(sources) == set(SOURCES) | {"package"}, "sources")
    for path in SOURCES:
        if path.startswith("docs/benchmarks/"):
            require(sha(ROOT / path) == sources[path], f"protocol {path}")
    if git:
        hashes = git_sources(REVISION, SOURCES, PACKAGE)
        package = digest(canonical({p: hashes.pop(p) for p in PACKAGE}))
        require(sources == dict(hashes, package=package), "Git source identities")


def check_samples(doc):
    tier = doc["tier"]
    target = expected(tier)
    require(canonical(target) == canonical(doc["reference"]), "observed reference")
    gate = digest(canonical(target))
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
                require(type(row[unit]) is int and row[unit] > 0, "elapsed duration")
    return len(ARMS) * len(order)


def check(doc, tier, sources, wheel):
    require(
        set(doc)
        == {"reference", "tier", "host", "sources", "workers", "gate", "warmup", "samples"},
        "document",
    )
    require(doc["tier"] == tier, "tier")
    host = doc["host"]
    require(host["revision"] == REVISION and host["python"] == "3.12.16", "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "platform")
    require(host["model"] and len(host["cpus"]) == 1 and host["environment"] == ENV, "host")
    require(type(host["cpus"][0]) is int and host["cpus"][0] >= 0, "affinity")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "schedule")
    require(doc["sources"] == sources and set(sources) == set(SOURCES) | {"package"}, "sources")
    inputs = manifest(tier)
    workers = doc["workers"]
    require(set(workers) == set(ARMS), "arms")
    require(len({w["pid"] for w in workers.values()}) == len(ARMS), "distinct processes")
    for name, w in workers.items():
        require(
            set(w) == {"pid", "host", "inputs", "reference", "versions", "wheel", "build"},
            "identity fields",
        )
        require(type(w["pid"]) is int and w["pid"] > 0, "pid")
        require(w["host"] == host and w["inputs"] == inputs, "worker input")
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
        (("reference", "before"), "wrong"),
        (("reference", "warnings"), -1),
        (("reference", "stdout"), "unexpected"),
        (("reference", "dtype"), "wrong"),
        (("reference", "data"), ""),
        (("reference", "shape"), ""),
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
        (("workers", "current", "build", "kernel_threads"), 2),
        (("workers", "current2", "build", "target"), "aarch64"),
        (("warmup", "current2", "cpu"), 0),
        (("samples", 1, "arms", "current", "extra"), 0),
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
                    (("samples", 4, "arms", arm, unit), 1.5),
                    (("samples", -1, "arms", arm, unit), False),
                    (("samples", 2, "arms", arm, unit), 0),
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
    verify_sources(sources, git)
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
        print(tier, n, "timed visits verified")
        invocations += n
    require(invocations == 3744 and failed == 1742, "all timed visits and controls")
    print(invocations, "timed visits,", "78 warm-ups,", failed, "mutations rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
