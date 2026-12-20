"""Verify the paired comparisons and replay the science separately from the clocks."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.gaussian_pruning import long, study
from docs.benchmarks.gaussian_pruning.study import ARM, BATCH, CASES, HERE, LONG, SEED
from docs.benchmarks.populations import study as base
from docs.benchmarks.populations import visit
from docs.benchmarks.record_checks import git_sources, paired

PROJECT = "https://github.com/BowangLan/rastropy"
REVISION = "dbea6ac00e8c70537d7c09e3a935498d5f30756c"
RUN = 50675928400
SOURCE = dict(
    files=343, combined="f08a0ea8f729cfba99a6ea1865168072a074e6c73210ae736b4a0e86a611ecdd"
)
JOBS = {
    **dict.fromkeys(("low", "flare", "binary", "agn"), 156370356449),
    **dict.fromkeys(base.SIMULATED, 156370356656),
    "gj1243": 156370356581,
    "quiet50": 156370357347,
    "dip50": 156370356285,
}
HASHES = {
    "agn": "b9fcdee2385851b9b98591496e90dd922d2824de3b872c560d7b88efd152edcf",
    "binary": "349586e079949aa98a28a31511e46b9cccf04b184538e3a28ca624be555b33a2",
    "dip50": "b0b02fc94e8366073c93919fc8e30ef7767dbd4d8c6bc8093c4dfe0dda3181e3",
    "excursion": "5c7b8a2256662f1cb8ea00669c0c49dc441889c3eb89e9f238192fa443835c1a",
    "flare": "4f9b7b643c380e14caed8f07cce0c5e41ef3fbf2bbb4f74a35f9ad60f2181bfd",
    "frequent": "314afaaf2ecd2329f798651a0cfc0b2b349e9ae0c74c796f07f417704ed635e5",
    "gj1243": "047a925c6ecc9a44346f66f74186593de50bca6e69eb14b08a23c660bea063c9",
    "low": "1713985ff93371754d9b7051f89b4db6a1c4536756662b8e2895875981fb9b35",
    "noise": "db2a39bb5738d56be59a6bc31d5d418d53a4500fdf4705f0a4cae90c1ea51c40",
    "quiet50": "759ece7ab1780563acef0719fa74b87f59e964515071e9cf4309509fbe6f1990",
}
PAIRS = {
    "current": ("stock", "control", "rust", "repeat"),
    "change": ("reverse", "previous", "rust", "repeat"),
    "earlier": ("stock", "control", "reverse", "previous"),
}


def verify_git():
    """Tie the measurement to one source tree and audit the reverse comparison."""
    names = (HERE / "sources.txt").read_text().splitlines()
    files = git_sources(REVISION, study.FILES, names)
    require(dict(files=len(files), combined=digest(canonical(files))) == SOURCE, "source identity")
    for name in study.FILES:
        if name.startswith(("docs/", "examples/")):
            require(sha(ROOT / name) == files[name], name)
    solver = "rust/src/measure_blocks.rs"
    new = "rust/src/measure_blocks/functional.rs"
    before = git_sources(
        study.BASELINE,
        ("Cargo.lock", "Cargo.toml", "build.rs", "uv.lock", "pyproject.toml"),
        [p for p in names if p != new],
    )
    require(before[solver] == study.KERNEL, "reverse source")
    require([p for p in before if before[p] != files[p]] == [solver], "other sources changed")
    diff = subprocess.check_output(
        ["git", "diff", "--name-only", study.BASELINE, REVISION, "--", "src/rastropy", "rust"],
        cwd=ROOT,
        text=True,
    )
    require(diff.splitlines() == [solver, new], "reverse comparison")


def long_outcome(case, result):
    """Use the recorded integer locations to independently reconstruct edges and saved bytes."""
    require(case in LONG, "long curve")
    series = long.samples(case)
    ((t, _, _),) = series
    ids = result["indices"]
    require(all(type(x) is int and 0 <= x <= len(t) for x in ids), "edge indices")
    cells = np.concatenate((t[:1], (t[:-1] + t[1:]) * 0.5, t[-1:]))
    edges = [cells[ids]]
    require(result["edges"] == visit.signature([edges]), "boundaries")
    require(result["input"] == visit.signature(series), "simulation")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "boundaries.ecsv"
        table = visit.curve_table(edges)
        table.write(path, format="ascii.ecsv")
        require(result["rows"] == len(table) and result["ecsv"] == sha(path), "saved table")


def check_result(case, d):
    require(case in JOBS and d["case"] == case, "workload")
    study.verify(d)
    require(d["run"] == str(RUN) and d["attempt"] == "1", "hosted run")
    require(d["sources"] == SOURCE and d["host"]["revision"] == REVISION, "sources")
    require(d["host"]["model"] and d["host"]["platform"].startswith("Linux-"), "CPU and OS")
    modules = {"astropy.stats.bayesian_blocks", "numpy._core._multiarray_umath"}
    if case not in LONG:
        modules.add("scipy.ndimage._nd_image")
    reference = d["workers"]["stock"]["reference"]
    require(set(reference) == modules, "reference modules")
    require(all(re.fullmatch("[a-f0-9]{64}", h) for h in reference.values()), "runtime digest")
    for arm, info in d["workers"].items():
        require(type(info["pid"]) is int and info["pid"] > 0, "process")
        rss = [v["kib"] for row in d["rounds"] for v in row["arms"][arm]]
        require(rss == sorted(rss), "peak memory decreased")
        if ARM[arm]:
            require(info["build"]["target"] == "x86_64-unknown-linux-gnu", "platform")
    if case in LONG:
        long_outcome(case, d["outcome"])


def read(case):
    require(case in CASES, "case name")
    raw = (HERE / f"{case}.json").read_bytes()
    require(digest(raw) == HASHES[case], "hosted record")
    d = json.loads(raw)
    require(raw == canonical(d) + b"\n", "record encoding")
    check_result(case, d)
    return d


def all_records(*, git=False):
    require(set(HASHES) == set(JOBS) == set(CASES), "coverage")
    if git:
        verify_git()
    machines = {}
    docs = {}
    for case in CASES:
        d = docs[case] = read(case)
        info = [d["host"], d["binaries"], d["workers"]["stock"]["reference"]]
        require(machines.setdefault(JOBS[case], info) == info, "inconsistent runner")
    require(len(machines) == 5, "runner count")
    return docs


def replay(d, folder):
    """Rerun the whole job with the current candidate. No new timing evidence."""
    import rastropy as rt
    from rastropy.stats import bayesian_blocks

    case = d["case"]
    require(study.inputs(folder, case) == d["inputs"], "input changed")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "now.ecsv"
        if case in LONG:
            before = visit.signature(long.samples(case))
            actual, _, _ = long.visit(path, case, bayesian_blocks, rt, before)
        else:
            before = visit.signature(visit.load(case, folder))
            actual, _, _ = visit.visit(folder, path, case, bayesian_blocks, rt, before)
    require(actual == d["outcome"], "replayed output")


def analyze(d):
    case = d["case"]
    rows = []
    for r in d["rounds"][1:]:
        row = {}
        for key, visits in r["arms"].items():
            row[key] = {c: sum(v["timings"][c] for v in visits) for c in base.CLOCKS}
        rows.append(row)
    require(len(rows) == 12, "paired rounds")
    divisor = BATCH[case] * 1_000_000_000
    clocks = {
        clock: {k: paired(rows, SEED, arms, clock, divisor) for k, arms in PAIRS.items()}
        for clock in base.CLOCKS
    }
    return dict(
        clocks=clocks,
        peak={
            arm: max(v["kib"] for row in d["rounds"] for v in row["arms"][arm]) / 1024
            for arm in ARM
        },
        rounds=rows,
        batch=BATCH[case],
        output=d["outcome"],
        model=d["host"]["model"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="verify both measured source trees")
    parser.add_argument("--replay", type=Path, help="local directory of pinned Kepler observations")
    args = parser.parse_args()
    docs = all_records(git=args.git)
    for case, d in docs.items():
        if args.replay:
            replay(d, args.replay)
        score = analyze(d)["clocks"]["cpu"]["current"]
        print(case, score["decision"], score["ratio"])
