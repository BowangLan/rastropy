"""Balanced paired comparison of the stock, released and screened BLS implementations."""

import random
import subprocess
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.arm_bls import bounds
from docs.benchmarks.astropy8_cost import study as previous
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.record_checks import paired

HERE = Path(__file__).resolve().parent
SEED = 4172026
ARMS = ("stock", "control", "preview", "prior", "rust", "repeat")
WORKER = dict(zip(ARMS, ("stock", "control", "rust", "repeat", "rust", "repeat"), strict=True))
CASES = 8192
TESTS = ("likelihood", "snr")
PAIRS = {
    "stock / rust": (*ARMS[:2], *ARMS[4:]),
    "preview / rust": ARMS[2:],
    "stock / preview": ARMS[:4],
}
FILES = (
    *previous.FILES,
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "LICENSE",
    "scripts/build_sdist.py",
    "scripts/verify_wheel.py",
    *(
        f"scripts/astropy8/{file}"
        for file in ("stage.py", "pyproject.toml", "uv.lock", "README.md")
    ),
    ".github/workflows/arm-bls.yml",
    "docs/benchmarks/bls_screen/stress.py",
    "docs/benchmarks/bls_screen/bounds.py",
    "docs/benchmarks/snr_screen/stress.py",
    *(
        f"docs/benchmarks/arm_bls/{file}"
        for file in (
            "METHOD.md",
            "PROOF.md",
            "bounds.py",
            "study.py",
            "measure.sh",
            "check.py",
            "run.py",
        )
    ),
)


def inputs():
    sources = subprocess.check_output(
        ["git", "ls-files", "--", "rust/src", "src/rastropy"], cwd=ROOT, text=True
    ).splitlines()
    package = [name for name in sources if name.endswith((".py", ".rs"))]
    require("rust/src/bls/unit/arm.rs" in package, "untracked candidate")
    require(len(set(FILES)) == len(FILES), "duplicate study source")
    return {name: sha(ROOT / name) for name in (*FILES, *package)}


def schedule(practice=False):
    if practice:
        return [list(ARMS)]
    rng = random.Random(SEED)
    order = list(ARMS)
    rng.shuffle(order)
    group = [[order[(s + i) % 6] for i in (0, 1, 5, 2, 4, 3)] for s in range(6)]
    rng.shuffle(group)
    require(all(Counter(c) == Counter(ARMS) for c in zip(*group, strict=True)), "positions")
    require(
        Counter(p for r in group for p in pairwise(r)) == Counter(permutations(ARMS, 2)),
        "neighbors",
    )
    return [list(ARMS), *group]


def candidate(arm):
    require(arm in ARMS, "arm")
    return arm in ("rust", "repeat")


def gate(checks, host, practice):
    bounds.check()
    require(set(checks) == {"7", "8"}, "both versions")
    for api, row in checks.items():
        require(row["host"] == host["label"], "architecture")
        require(
            row["python"] == previous.VERSION and row["numpy"] == previous.NUMPY, "Python stack"
        )
        require(row["astropy"] == ("7.2.4" if api == "7" else previous.AP), "reference version")
        require(row["edition"] == ("0.13.0" if api == "7" else previous.EDITION), "build version")
        require(row["fused"] == (host["label"] in ("arm", "apple")), "fold order")
        require(set(row["objectives"]) == set(TESTS), "objectives")
        require(row["objectives"]["likelihood"] == row["objectives"]["snr"], "same defined trials")
        for summary in row["objectives"].values():
            require(summary["cases"] == (64 if practice else CASES), "corpus")
            require(summary["compared"] + summary["no_fit"] == summary["trials"], "trial coverage")
            require(
                0 < summary["delegated"] <= summary["no_fit"] and summary["compared"] > 0,
                "valid and no-fit grids",
            )
        if not practice:
            require(host["label"] in ("arm", "apple"), "native ARM64")
            require(row["objectives"]["snr"]["trials"] == 172808, "registered grid count")
    require(
        checks["8"]["solver"] == host["modules"]["astropy.timeseries.periodograms.bls._impl"],
        "timed reference",
    )


def summarize(rounds):
    require(len(rounds) == 6 and all(set(r) == set(ARMS) for r in rounds), "balanced rounds")
    return {
        clock: {key: paired(rounds, SEED, arms, clock) for key, arms in PAIRS.items()}
        for clock in ("cpu", "wall")
    }
