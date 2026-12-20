"""Replay structure, inputs, exact reference records and balanced WCS visits."""

import argparse
import json
import subprocess
from copy import deepcopy

from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development360.analysis import REVISIONS, path, read
from docs.benchmarks.development360.study import (
    BATCH,
    HERE,
    SOURCES,
    TASKS,
    arms,
    blocks,
    cases,
    expected,
    inputs,
)
from examples.legacy_pixel_scales import SIZES

EXPOSURES = {"medium": 257, "large": 4102, "super": 33127}
FILE_BYTES = {"medium": 46080, "large": 613440, "super": 4901760}
REFERENCE = {
    "astropy.wcs._wcs": "17e884fba75f2ff87fb37311fbcb5fdbc8e9246f91febd368e5c40ce8b816bc8",
    "astropy.wcs.utils": "04c350ccf67241627691f2f4a9bf86a02d066def4186015d3e510c60ca9f4f9d",
    "astropy.wcs.wcs": "dff6364eabb6e297f05ff282e7613732167045342c14461082037d60cf7c5cf5",
}
BINARY = "57e7fcc54a71c400b336ba0ec4432ab7971aec3b1b7def35ba67a022b24be73c"


def check_worker(arm, worker, host, files, build):
    require(worker["host"] == host and worker["inputs"] == files, "worker identity")
    require(worker["reference"] == REFERENCE, "Astropy sources")
    require(worker["versions"] == ["7.2.4", "2.5.5", "8.4", "0.21.0"], "versions")
    if arm in ("current", "copies"):
        require(worker["binary"] == BINARY and worker["build"] == build, "binary")
        require(
            build["profile"] == "release"
            and build["opt_level"] == "3"
            and not build["fast_math"]
            and not build["debug_assertions"]
            and build["target"] == "x86_64-unknown-linux-gnu"
            and build["kernel_threads"] == 1,
            "build",
        )
    else:
        require(worker["binary"] is None and worker["build"] is None, "stock process")


def check(task, doc, revision, sources, reference):
    require(doc["task"] == task and doc["sources"] == sources, "source")
    host = doc["host"]
    require(
        host["environment"] == ENV
        and host["python"] == "3.12.16"
        and host["model"]
        and host["revision"] == revision
        and "Linux" in host["platform"]
        and "x86_64" in host["platform"]
        and len(host["cpus"]) == 1
        and host["schedule"] == sources["docs/benchmarks/development275/schedule.py"],
        "host",
    )
    workers = doc["processes"]
    sequence = arms(task)
    require(
        set(workers) == set(sequence) and len({v["pid"] for v in workers.values()}) == 4,
        "processes",
    )
    files = inputs(task)
    for arm, worker in workers.items():
        check_worker(arm, worker, host, files, workers["current"]["build"])
    gate = doc["gate"]
    require(set(gate) == set(cases(task)), "gate cases")
    require(digest(canonical(gate)) == reference["gate"], "independent Astropy process")
    if task in SIZES:
        catalog = gate["catalog"]
        require(
            catalog["units"] == ["arcsec", "arcsec", "arcsec2"]
            and catalog["rows"] == SIZES[task]
            and catalog["bytes"] == FILE_BYTES[task]
            and reference["exposures"] == EXPOSURES[task]
            and len(reference["max_relative"]) == 3
            and all(0 <= v < 1e-14 for v in reference["max_relative"]),
            "catalog values",
        )
    schedule = orders(sequence, blocks(task))
    require([s["order"] for s in doc["samples"]] == schedule, "order")
    fingerprints = {k: digest(canonical(v)) for k, v in gate.items()}
    total = 0
    peaks = dict.fromkeys(sequence, 0)
    for i, visit in enumerate([doc["warmup"], *(s["arms"] for s in doc["samples"])]):
        require(set(visit) == set(sequence), "arms")
        for arm in sequence:
            require(set(visit[arm]) == set(cases(task)), "operations")
            for case in cases(task):
                row = visit[arm][case]
                require(set(row) == {"wall", "cpu", "count", "rss", "output", "calls"}, "keys")
                for key in ("wall", "cpu", "count", "rss"):
                    require(type(row[key]) is int and row[key] > 0, key)
                require(row["rss"] >= peaks[arm], "decreasing peak")
                peaks[arm] = row["rss"]
                require(row["count"] == (BATCH[case] if i else 1), "batch")
                require(row["calls"] == ({} if i else expected(task, case, arm)), "dispatch")
                require(row["output"] == fingerprints[case], "output")
                if i:
                    total += row["count"]
    return total


def exercise(task, doc, check_record):
    case = cases(task)[0]
    for keys, change in (
        (("samples", 1, "order"), []),
        (("samples", 2, "arms", "current", case, "count"), True),
        (("samples", 3, "arms", "stock", case, "cpu"), -1),
        (("samples", 4, "arms", "control", case, "wall"), 0),
        (("samples", 5, "arms", arms(task)[2], case, "output"), "0" * 64),
        (("samples", 6, "arms", "current", case, "rss"), 1),
        (("samples", 7, "arms", "current", case, "calls"), {"unexpected": 1}),
        (("warmup", "current", case, "calls"), {}),
        (("warmup", "current"), {}),
        (("processes", "current", "binary"), None),
        (("processes", "stock", "binary"), BINARY),
        (("processes", "control", "inputs"), {}),
        (("processes", "stock", "reference"), {}),
        (("host", "cpus"), [0, 1]),
        (("gate", case), {}),
        (("sources", "Cargo.lock"), ""),
    ):
        damaged = deepcopy(doc)
        ptr = damaged
        for key in keys[:-1]:
            ptr = ptr[key]
        ptr[keys[-1]] = change
        try:
            check_record(damaged)
        except ValueError:
            continue
        raise AssertionError(f"undetected change at {keys}")


def verify(git=False):
    pins = json.loads((HERE / "pins.json").read_bytes())
    local = HERE / "reference.json"
    require(sha(local) == pins["reference"], "local reference")
    reference = json.loads(local.read_bytes())
    require(set(reference) == set(TASKS), "reference coverage")
    for campaign, revision in REVISIONS.items():
        sources = read("sky", campaign)["sources"]
        require(set(sources) == set(SOURCES), "source set")
        if git:
            for name, expected_hash in sources.items():
                content = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT)
                require(digest(content) == expected_hash, name)
        require(set(pins[campaign]) == set(TASKS), "tasks")
        for task in TASKS:
            record = read(task, campaign)
            file = path(task, campaign)
            require(sha(file) == pins[campaign][task], "public record")
            require(file.read_bytes() == canonical(record) + b"\n", "encoding")
            require(record["gate"] == read(task)["gate"], "campaign output")

            def check_record(candidate, task=task, revision=revision, sources=sources):
                return check(task, candidate, revision, sources, reference[task])

            n = check_record(record)
            exercise(task, record, check_record)
            print(campaign, task, n, "measured calls or file jobs, 16 changes rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--git", action="store_true")
    verify(parser.parse_args().git)
