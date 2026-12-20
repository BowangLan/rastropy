"""Paired remeasurement on the exact 33 archived light curves and grids."""

import random
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import REFERENCE, canonical, digest
from docs.benchmarks.keller_sample import study as original
from docs.benchmarks.keller_sample.verify import read
from docs.benchmarks.record_checks import git_sources

HERE = Path(__file__).resolve().parent
PREVIEW = "282d7c7ab518daa4b544e36a3b1893454c7a4a98"
SEED = 3912026
TARGETS, SHARDS = original.TARGETS, original.SHARDS
ARMS = ("stock", "control", "preview", "second", "rust", "repeat")
CANDIDATES = ("preview", "current")
PACKAGE = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "LICENSE",
    "README.md",
)
STUDY = (
    ".github/workflows/bls-screen.yml",
    "docs/benchmarks/period_checks.py",
    "docs/benchmarks/record_checks.py",
    "docs/benchmarks/keller_sample/analysis.py",
    "docs/benchmarks/keller_sample/verify.py",
    *(f"docs/benchmarks/keller_sample/target{i:02d}.json" for i in range(len(TARGETS))),
    *(
        f"docs/benchmarks/bls_screen/{x}"
        for x in ("study.py", "measure.sh", "run.py", "METHOD.md", "PROOF.md", "sources.txt")
    ),
)
FILES = tuple(dict.fromkeys((*PACKAGE, *original.FILES, *STUDY)))
MODULES = {f"astropy.timeseries.periodograms.bls.{k}" for k in ("methods", "_impl", "core")} | {
    "numpy._core._multiarray_umath"
}


def schedule():
    """One six-row Williams square per runner, followed by three extra rows."""
    rng = random.Random(SEED)
    arms = list(ARMS)

    def square():
        rng.shuffle(arms)
        block = [[arms[(i + j) % 6] for j in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(block)
        require(all(Counter(c) == Counter(ARMS) for c in zip(*block, strict=True)), "positions")
        require(
            Counter(e for row in block for e in pairwise(row)) == Counter(permutations(ARMS, 2)),
            "neighbors",
        )
        return block

    parts = [square() for _ in range(SHARDS)]
    plan = [parts[i % SHARDS][i // SHARDS] for i in range(6 * SHARDS)]
    plan.extend(square()[: len(TARGETS) - len(plan)])
    require(len(plan) == len(TARGETS), "subjects")
    return plan


PLAN = schedule()


def variant(arm):
    require(arm in ARMS, "arm")
    if arm in REFERENCE:
        return None
    return "preview" if arm in ("preview", "second") else "current"


def worker_arm(arm):
    return {"preview": "rust", "second": "repeat"}.get(arm, arm)


def sources(revision=None):
    paths = (HERE / "sources.txt").read_text().splitlines()
    require(sorted(set(paths)) == paths and "rust/src/bls/unit.rs" in paths, "package list")
    old = git_sources(PREVIEW, PACKAGE, [p for p in paths if p != "rust/src/bls/unit.rs"])
    if revision is None:
        new = {p: sha(ROOT / p) for p in (*FILES, *paths)}
    else:
        new = git_sources(revision, FILES, paths)
    changed = {p for p in old if old[p] != new[p]}
    require(changed - {"README.md"} == {"rust/src/bls.rs"}, "isolate the new filter")
    return {
        label: dict(files=len(files), combined=digest(canonical(files)))
        for label, files in zip(CANDIDATES, [old, new], strict=True)
    }


def verify(d, index, smoke=False):
    require(d["index"] == index and d["complete"] is True, "complete target")
    require(d["shard"] == index % SHARDS and d["order"] == PLAN[index], "schedule")
    require(d["preview"] == PREVIEW, "preview source")
    require(set(d["binaries"]) == set(d["sources"]) == set(CANDIDATES), "variants")
    require(set(d["builds"]) == set(CANDIDATES), "builds")
    host = d["host"]
    require(len(host["cpus"]) == 1 and host["python"] == "3.12.16", "one CPU")
    require(host["environment"] == ENV and host["platform"].startswith("Linux-"), "environment")
    require("x86_64" in host["platform"] and d["features"] == ["avx2", "fma"], "ISA")
    require(d["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "stack")
    require(set(d["stack"]["modules"]) == MODULES, "module set")
    hashes = list(d["stack"]["modules"].values())
    for label in CANDIDATES:
        build = d["builds"][label]
        require(build["profile"] == "release" and build["opt_level"] == "3", "release")
        require(build["kernel_threads"] == 1 and not build["debug_assertions"], "threads")
        require(not build["fast_math"] and build["target"] == "x86_64-unknown-linux-gnu", "build")
        require(set(d["binaries"][label]) == {"wheel", "native"}, "artifacts")
        hashes.extend(d["binaries"][label].values())
        hashes.append(d["sources"][label]["combined"])
    require(all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes), "digest")
    require(d["binaries"]["preview"]["native"] != d["binaries"]["current"]["native"], "distinct")
    original.verify_science(d["science"], index, smoke)
    expected = canonical(d["science"])
    if not smoke:
        require(expected == canonical(read(index)["science"]), "archived result drift")
    for arm, visit in zip(PLAN[index], d["visits"], strict=True):
        original.verify_visit(visit, arm, digest(expected))
        key = variant(arm)
        binary = d["binaries"][key]["native"] if key else None
        require(visit["native"] == binary, "installation")
