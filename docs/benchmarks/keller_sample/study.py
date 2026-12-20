"""Membership of the fixed search and verification shared by driver and result reader."""

import re

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, SCIENCE, canonical, digest
from docs.benchmarks.keller_sample.archive import HERE, catalog
from docs.benchmarks.keller_sample.scoring import labels, score
from examples.keller_population import BANDS, cuts, read

SHARDS = 5
TARGETS = tuple(r["name"] for r in catalog())
PLAN = orders(ARMS, 9)[: len(TARGETS)]
FILES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "build.rs",
    "uv.lock",
    ".github/workflows/keller-sample.yml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/eclipse_grid/study.py",
    "docs/benchmarks/eclipse_grid/worker.py",
    "docs/benchmarks/eclipse_grid/run.py",
    "benchmarks/__init__.py",
    "benchmarks/keller_bls.py",
    "examples/keller_population.py",
    *(
        f"docs/benchmarks/keller_sample/{name}"
        for name in (
            "archive.py",
            "targets.csv",
            "epochs.csv",
            "burdge.csv",
            "provenance.json",
            "METHOD.md",
            "measure.sh",
            "run.py",
            "study.py",
            "scoring.py",
            "worker.py",
            "sources.txt",
        )
    ),
)


def sources():
    paths = (HERE / "sources.txt").read_text().splitlines()
    require(paths == sorted(set(paths)), "source list")
    hashes = {p: sha(ROOT / p) for p in (*FILES, *paths)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def check_band(x, band, n, span, truth):
    hi, k, nwidths = (0.01, 3000, 8) if band == "short" else (0.1, 18000, 13)
    m = int(span * k) + 1
    require(x["sizes"] == [n, m, nwidths] and x["baseline_days"] == span, "grid shape")
    require(x["df"] == 0.0005 / (hi * span) and x["truth"] == truth, "frequency step and reference")
    require(x["objective"] == "likelihood" and x["oversample"] == 10, "fit")
    require(set(x["sha256"]) == {*SCIENCE, "mask"}, "fields")
    for h in (*x["sha256"].values(), x["state"], x["input_sha256"]):
        require(re.fullmatch(r"[0-9a-f]{64}", h), "fingerprint")
    require(x["sha256"]["power"] == x["sha256"]["log_likelihood"], "likelihood power")
    expected = {k: [[m], [8], "<f8", 1287, "NoneType"] for k in SCIENCE}
    expected["mask"] = [[n], [1], "|b1", 1287, "NoneType"]
    require(x["layouts"] == expected, "array layouts")
    ids = [r["index"] for r in x["ties"]]
    require(ids == sorted(set(ids)) and 0 <= ids[0] <= ids[-1] < m, "maximum order")
    for r in x["ties"]:
        require(re.fullmatch(r"[a-f0-9]{64}", r["mask"]), "tied mask")
        require(r["steps"] == abs(1 / r["days"] - 1 / truth) / x["df"], "peak separation")
    c = x["candidate"]
    first = x["ties"][0]
    require(first["mask"] == x["sha256"]["mask"] and c["in_transit"] == x["inside"], "transit mask")
    require(
        c["index"] == ids[0] == x["winner"] and c["days"] == first["days"], "first global maximum"
    )
    require(x["recovered"] == (first["steps"] <= 1) and c["power"] == x["peak"] > 0, "likelihood")
    p = c["days"]
    accepted = (
        c["duration"] <= p / 2
        and abs(p - 0.02) > 0.0005
        and abs(p - 0.1) > 0.0005
        and x["inside"] >= 5
    )
    require(c["accepted"] is accepted, "post selection")


def verify_science(item, index, smoke=False):
    name = TARGETS[index]
    require(item["name"] == name and item["smoke"] is smoke, "target identity")
    t, flux, error = read(HERE / "epochs.csv", name)
    if smoke:
        t = t * (6.0 / t[-1])
    require(item["initial"] == cuts(flux, error), "preselection")
    bands = item["bands"]
    require(set(bands) == set(BANDS), "both bands")
    for band, x in bands.items():
        check_band(x, band, len(t), float(np.ptp(t)), labels(name)["keller"])
        require(x["input_sha256"] == digest(np.stack([t, flux])), "photometry")
    require(item["decision"] == score(name, bands), "joint result")


def verify_visit(visit, arm, output):
    require(visit["arm"] == arm and visit["output"] == output, "outcome agreement")
    require(type(visit["kib"]) is int and visit["kib"] > 0, "peak resident memory")
    times = visit["clocks"]
    require(set(times) == {"read", *BANDS}, "clock stages")
    pairs = [times["read"]]
    for band in BANDS:
        b = times[band]
        require(set(b) == {"search", "grid", "route"}, "band clocks")
        require(b["route"] == (None if arm in REFERENCE else [1, 0, 1, True]), "route")
        pairs.extend((b["grid"], b["search"]))
    for pair in pairs:
        require(len(pair) == 2 and all(type(q) is int and q > 0 for q in pair), "timing")


def verify(d, index, smoke=False):
    require(d["complete"] is True and d["index"] == index, "complete matched run")
    require(d["shard"] == index % SHARDS and d["order"] == PLAN[index], "schedule")
    require(d["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
    require(d["build"]["profile"] == "release" and not d["build"]["fast_math"], "release")
    require(d["build"]["opt_level"] == "3" and d["build"]["kernel_threads"] == 1, "build")
    require(not d["build"]["debug_assertions"], "debug")
    verify_science(d["science"], index, smoke)
    outcome = digest(canonical(d["science"]))
    for arm, visit in zip(d["order"], d["visits"], strict=True):
        verify_visit(visit, arm, outcome)
