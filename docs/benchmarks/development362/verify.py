"""Verify matched FITS jobs, their controls and the exact published sources."""

import argparse
import json
import re
import subprocess
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development362.reference import IDENTIFIERS, PHOTOMETRY, REDSHIFTS
from docs.benchmarks.development362.study import (
    BLOCKS,
    CLOCKS,
    FIELDS,
    HERE,
    LAYOUTS,
    PATHS,
    ROW_BYTES,
    SOURCES,
    TASKS,
    orders,
    route,
    truth,
)

REVISION = "be4bc8323899e2240e698fffe0a7a51108a1f3e2"
RUN = 50581841919
ASTROPY = {
    "astropy.io.fits.connect": "12197ea2feafb9213bfeca9e40795d260ada1f3094f4025a69adaeb28d838eeb",
    "astropy.table.column": "f6a4eb48842c1373ba0254a37edd5de299b7be3325f6d6b65ba838b38702b14b",
    "astropy.table.operations": "01d25e015775fc516503fc0ad35ffbd3a5db464a7fc8ba6ef5980f6c02f5c7ec",
    "astropy.table.table": "d2d7b0b644c84ad095802ba394cba0988527e53d30ce191e75c12fcebf6bb611",
}
# Preflight signatures include all output header and padding bytes.
FITS = {
    "medium": "379b234c6955f06aa2e54ff0e49fc55f1ff3c22ff71007482b17499e556ec2f4",
    "large": "0796197b97983580be219a8eb2bd69b21a6ef1a8a86e0d06f2bcb8ed5f6ff03e",
    "super": "d3c4ee6e5dabdf2732eee5eb5d38770f24a3b611d7385997ba86f3df52496904",
}
WARNINGS = "03110a2eda37cd326ae00f42c603b6a29e711e94910ba03e5d92dd114aead48f"


def read(tier):
    require(tier in TASKS, "tier")
    return json.loads((HERE / f"{tier}.json").read_bytes())


def expected_stack(kind, ref):
    """Infer the measured memory layout from the independent binary record map."""
    positions = []
    for label, width, keys, info in zip(
        ("photo", "z"),
        (449, 55),
        (PHOTOMETRY, (*IDENTIFIERS, *REDSHIFTS)),
        ref["tables"],
        strict=True,
    ):
        by_position = sorted(info, key=lambda k: info[k]["offset"])
        for key in by_position if kind == "wide" else keys:
            spec = info[key]
            # The FITS reader unpacks L into one dense byte. DCHISQ is the
            # single five-float vector. Its second dimension has stride 4.
            stride = 1 if spec["code"] == "L" else width
            tail = [4] if spec["code"] == "5E" else []
            name = f"{key}_{label}" if key in IDENTIFIERS else key
            positions.append(
                [
                    name,
                    spec["sha256"],
                    1281 if tail else 1283,
                    [spec["size"], *tail],
                    [stride, *tail],
                    spec["unit"],
                ]
            )
    require(len(positions) == FIELDS[kind], "fields")
    require(sum(x[3][0] for x in positions) == ROW_BYTES[kind], "width")
    return dict(
        rows=ref["rows"],
        fields=len(positions),
        packed=ref["rows"] * ROW_BYTES[kind],
        names=[p[0] for p in positions],
        storage=digest(canonical(positions)),
        values=digest(canonical([p[1] for p in positions])),
    )


def check_gate(doc, tier, ref):
    gate = doc["gate"]
    require(set(gate) == set(LAYOUTS), "layouts")
    jobs = []
    for kind, record in gate.items():
        require(set(record) == set(CLOCKS), "clock coverage")
        require(record["stack"] == expected_stack(kind, ref), "layout and all column checksums")
        job = record["job"]
        require(job["rows"] == ref["selected"] and job["file"] == FITS[tier], "FITS file")
        require(job["size"] == 8640 + ((70 * ref["selected"] + 2879) // 2880) * 2880, "blocks")
        require(job["names"] == [*PHOTOMETRY, *REDSHIFTS], "selected columns")
        units = [None] * 3 + ["deg"] * 2 + ["nanomaggy"] * 5 + [None] * 6
        require(job["units"] == units, "unit labels")
        require(job["indices"] == ref["indices"] and job["payload"] == ref["payload"], "rows")
        require(digest(canonical(job["warnings"])) == WARNINGS, "warnings")
        jobs.append(job)
    require(jobs[0] == jobs[1], "column projection")


def check_environment(doc, ref, sources, binary):
    host = doc["host"]
    require(host["revision"] == REVISION and host["python"] == "3.12.16", "runtime")
    require("Linux" in host["platform"] and "x86_64" in host["platform"], "OS")
    require(host["model"] and len(host["cpus"]) == 1 and host["environment"] == ENV, "host")
    require(host["schedule"] == sources["docs/benchmarks/development275/schedule.py"], "source")
    require(doc["sources"] == sources and set(sources) == set(SOURCES), "inputs")
    workers = doc["workers"]
    require(set(workers) == set(PATHS), "paths")
    require(len({w["pid"] for w in workers.values()}) == len(workers), "distinct processes")
    for name, item in workers.items():
        require(item["host"] == host and item["inputs"] == ref["inputs"], "worker inputs")
        require(item["versions"] == ["7.2.4", "2.5.5"] and item["reference"] == ASTROPY, "stack")
        b = item["build"]
        if name.endswith("-current"):
            require(item["binary"] == binary and re.fullmatch("[0-9a-f]{64}", binary), "binary")
            require(
                b
                and b["profile"] == "release"
                and b["opt_level"] == "3"
                and b["target"] == "x86_64-unknown-linux-gnu"
                and b["fast_math"] is b["debug_assertions"] is False
                and b["kernel_threads"] == 1,
                "Rust build",
            )
        else:
            require(item["binary"] is b is None, "reference isolation")


def check_samples(doc, blocks):
    order = [r["order"] for r in doc["samples"]]
    require(order == orders(blocks), "order")
    for i in range(0, len(order), 6):
        block = order[i : i + 6]
        require(all(Counter(x) == Counter(PATHS) for x in zip(*block, strict=True)), "positions")
        neighbors = Counter(pair for row in block for pair in pairwise(row))
        require(neighbors == Counter(permutations(PATHS, 2)), "ordered pairs")

    gates = {k: digest(canonical(v)) for k, v in doc["gate"].items()}
    peaks = dict.fromkeys(PATHS, 0)
    for i, arms in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(arms) == set(PATHS), "coverage")
        for name, row in arms.items():
            require(set(row) == {"job", "stack", "calls", "rss", "output"}, "row fields")
            require(row["output"] == gates[name.split("-")[0]], "observation")
            require(row["calls"] == ({} if i else route(name)), "dispatch")
            require(type(row["rss"]) is int and row["rss"] > 0 and row["rss"] >= peaks[name], "RSS")
            peaks[name] = row["rss"]
            for key in CLOCKS:
                require(set(row[key]) == {"cpu", "wall"}, "clocks")
                require(all(type(v) is int and v > 0 for v in row[key].values()), "durations")
            for unit in ("cpu", "wall"):
                require(row["stack"][unit] < row["job"][unit], "nesting")
    return len(PATHS) * len(order)


def check(doc, tier, sources, binary):
    require(doc["tier"] == tier, "tier")
    ref = truth(tier)
    check_environment(doc, ref, sources, binary)
    check_gate(doc, tier, ref)
    return check_samples(doc, BLOCKS[tier])


def exercise(doc, checker):
    broken_cases = [
        (("tier",), "unknown"),
        (("host", "cpus"), [0, 1]),
        (("sources", "rust/src/hstack.rs"), "changed"),
        (("workers", "wide-stock", "inputs"), {}),
        (("workers", "wide-current", "reference"), {}),
        (("workers", "projected-stock", "pid"), doc["workers"]["wide-stock"]["pid"]),
        (("workers", "projected-current", "binary"), None),
        (("workers", "wide-repeat", "binary"), "injected"),
        (("workers", "wide-current", "build", "fast_math"), True),
        (("workers", "wide-current", "versions"), []),
        (("warmup", "wide-current", "calls"), {}),
        (("warmup", "projected-current", "calls"), {"unplanned": 1}),
        (("samples", 0, "order"), []),
        (("samples", 1, "arms", "wide-repeat", "stack", "cpu"), True),
        (("samples", 2, "arms", "wide-stock", "stack", "wall"), 0),
        (("samples", 3, "arms", "projected-current", "job", "wall"), 1),
        (("samples", 4, "arms", "projected-stock", "output"), "bad"),
        (("samples", 5, "arms", "wide-repeat", "rss"), 1),
        (("samples", -1, "arms", "wide-current", "calls"), route("wide-current")),
        (("samples", -1, "arms"), {}),
        (("gate", "wide", "stack", "storage"), "bad"),
        (("gate", "projected", "stack", "values"), "bad"),
        (("gate", "wide", "stack", "names", 0), "wrong"),
        (("gate", "projected", "stack", "packed"), 1),
        (("gate", "projected", "job", "file"), "bad"),
        (("gate", "wide", "job", "warnings"), []),
        (("gate", "projected", "job", "payload"), "bad"),
        (("gate", "projected", "job", "units", 6), "Jy"),
        (("gate", "wide", "job", "indices"), "bad"),
        (("gate", "wide", "job", "size"), 1),
    ]
    for path, value in broken_cases:
        altered = deepcopy(doc)
        node = altered
        for part in path[:-1]:
            node = node[part]
        node[path[-1]] = value
        try:
            checker(altered)
        except ValueError:
            continue
        raise AssertionError(f"accepted damaged record at {path}")
    return len(broken_cases)


def verify(git):
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(pins["revision"] == REVISION and pins["run"] == RUN, "identity")
    require(set(pins["records"]) == set(pins["binaries"]) == set(TASKS), "record set")
    sources = read("medium")["sources"]
    require(set(sources) == set(SOURCES), "source list")
    key = "docs/benchmarks/development362/reference.jsonl"
    require(sha(ROOT / key) == sources[key], "independent checksums")
    if git:
        for name, expected in sources.items():
            source = subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT)
            require(digest(source) == expected, name)
    total = 0
    for tier in TASKS:
        file = HERE / f"{tier}.json"
        doc = read(tier)
        require(sha(file) == pins["records"][tier], "raw job")
        require(file.read_bytes() == canonical(doc) + b"\n", "encoding")

        def checker(d, tier=tier):
            return check(d, tier, sources, pins["binaries"][tier])

        n = checker(doc)
        invalid = exercise(doc, checker)
        total += n
        print(tier, n, "complete FITS files and stacks,", invalid, "corruptions rejected")
    require(total == 432, "all jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
