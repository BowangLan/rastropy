"""Balanced fresh-process comparison with a repeated Astropy control."""

import json
import os
import random
import subprocess
import sys
from itertools import permutations
from pathlib import Path

from work import ATLAS, BATCH, CASES, SIZES, TIERS, WIDTH

from docs.benchmarks.development275.schedule import ROOT, host, require, sha

HERE = Path(__file__).resolve().parent
SEED = 3122026
ARMS = ("stock", "control", "current")
FILES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/gaussian_line.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/_gaussian.py",
    "src/rastropy/_gaussian_line.py",
    "src/rastropy/_config.py",
    "src/rastropy/_table_scope.py",
    "src/rastropy/__init__.py",
    "benchmarks/spectroscopy.py",
    "docs/benchmarks/development275/schedule.py",
    ".github/workflows/solar-lines.yml",
    *(
        f"docs/benchmarks/development312/{n}"
        for n in ("run.py", "work.py", "worker.py", "METHOD.md", "measure.sh")
    ),
)
PREPARED = "4081c6a2f2d08bc1a7867a726e34777c58bed57006ec70c26ad971ddae991c60"
INPUTS = {
    "medium": "dc91b806c23a73cc5baa511f5935e96acbc0136cb364e1ddbd0b2c8eaab6bbce",
    "large": "567245de8a04e754971285cf1cad3f5555d83d4bf2f859c806b545afa4d26130",
    "super": "17f7779355f724200adcc7dc866cbc360734bde08b41dde4f5cda3f53072db71",
}


def schedule():
    rng = random.Random(SEED)
    result = [list(ARMS)]
    for _ in range(2):
        block = [list(p) for p in permutations(ARMS)]
        rng.shuffle(block)
        result.extend(block)
    return result


def validate(row, arm, plan, gate, reference):
    tier = plan["tier"]
    scope = arm == "current"
    require(
        row["arm"] == arm and row["gate"] is gate and row["cpus"] == plan["host"]["cpus"], "role"
    )
    require(row["binary"] == (plan["binary"] if scope else None), "extension")
    require(row["packages"] == dict(astropy="7.2.4", numpy="2.5.5", scipy="1.18.1"), "versions")
    require(row["input"] == INPUTS[tier] and set(row["tasks"]) == set(CASES), "inputs")
    require(type(row["peak_kib"]) is int and row["peak_kib"] > 0, "RSS")
    for case, r in row["tasks"].items():
        require(all(type(r[k]) is int and r[k] > 0 for k in ("wall", "cpu")), "clock")
        expected = reference["tasks"][case]
        for key in ("solver", "digest", "warnings"):
            require(r[key] == expected[key], "reference product " + case)
        count = 1 if case == "fit" else BATCH[tier]
        require(r["count"] == count, "iterations")
        info = r["solver"]
        if case == "fit":
            n = SIZES[tier]
            require(info["windows"] == n // WIDTH and info["samples"] == n, "window coverage")
            require(0 < info["successes"] <= info["windows"], "fit status")
            require(info["nfev"] >= info["njev"] >= info["windows"], "solver calls")
            require(r["warnings"] == info["windows"] - info["successes"], "fit warnings")
            lines = info["nfev"] + 2 * info["windows"]
            derivatives = info["njev"]
        else:
            require(not info and not r["warnings"], "profile warnings")
            lines = 0 if case == "jacobian" else count
            derivatives = count - lines
        calls = {}
        if gate:
            for method, number in (("evaluate", lines), ("fit_deriv", derivatives)):
                if number:
                    calls[f"modeling.Gaussian1D.{method}|rust|spectral line"] = number
        path = dict(lines=lines, derivatives=derivatives, fallbacks=0, calls=calls)
        require(r["route"] == (path if scope else {}), "native dispatch")


def describe(folder, tier):
    (binary,) = (folder / "install/rastropy").glob("*.so")
    (wheel,) = (folder / "wheel").glob("*.whl")
    return dict(
        host=host(),
        tier=tier,
        seed=SEED,
        sources={f: sha(ROOT / f) for f in FILES},
        binary=sha(binary),
        wheel=sha(wheel),
        atlas=sha(folder / "solar"),
        prepared=sha(folder / "solar.npy"),
    )


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def run(folder, tier):
    plan = describe(folder, tier)
    require(tier in TIERS and plan["host"]["python"] == "3.12.16" and __debug__, "runtime")
    require(plan["prepared"] == PREPARED and plan["atlas"] == ATLAS, "data hashes")
    archive = dict(plan=plan, rounds=[])
    reference = None
    for i, order in enumerate(schedule()):
        entries = {}
        for arm in order:
            paths = [folder / "install", ROOT] if arm == "current" else [ROOT]
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, paths)))
            raw = subprocess.check_output(
                [
                    sys.executable,
                    "-Bs",
                    str(HERE / "worker.py"),
                    str(folder),
                    tier,
                    arm,
                    str(int(i == 0)),
                ],
                env=env,
                cwd=ROOT,
            )
            row = json.loads(raw)
            if reference is None:
                reference = row
            validate(row, arm, plan, i == 0, reference)
            entries[arm] = row
            print(i, arm, round(row["tasks"]["fit"]["wall"] / 1e9, 4), flush=True)
        archive["rounds"].append(dict(index=i, order=order, entries=entries))
        (folder / "run.tmp").write_bytes(canonical(archive))
        (folder / "run.tmp").replace(folder / "run.json")
    require(plan == describe(folder, tier), "drift")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), sys.argv[2])
