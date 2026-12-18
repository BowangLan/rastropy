"""Paired stock controls and scoped WCSAxes figures on one CPU."""

import hashlib
import json
import os
import random
import subprocess
import sys
from itertools import permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha

HERE = Path(__file__).resolve().parent
INPUT = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"
SIZES = {"medium": 16384, "large": 131072, "super": 899259}
ARMS = ("stock", "control", "current")
SEED = 3532026
OPEN = "Bbox.count_contains|rust|open rectangle"
PACKED = "Legend._auto_legend_data|numpy|packed offsets"
VERSIONS = {"astropy": "7.2.4", "numpy": "2.5.5", "pyarrow": "23.0.0", "matplotlib": "3.11.2"}


def sources():
    files = [
        "Cargo.toml",
        "Cargo.lock",
        "pyproject.toml",
        "uv.lock",
        "build.rs",
        "src/rastropy/__init__.py",
        "src/rastropy/_config.py",
        "src/rastropy/_plot_legends.py",
        "rust/src/plot.rs",
        "rust/src/lib.rs",
        "rust/src/short_stack_mad.rs",
        "rust/src/wcs_cache.rs",
        ".github/workflows/ztf-plots.yml",
        "docs/benchmarks/development275/schedule.py",
        "docs/benchmarks/development269/consumer/uv.lock",
        "docs/benchmarks/development269/consumer/pyproject.toml",
    ]
    files.extend(
        str((HERE / name).relative_to(ROOT))
        for name in ("collect.py", "visit.py", "sky.sh", "METHOD.md")
    )
    return {name: sha(ROOT / name) for name in files}


def schedule():
    rng = random.Random(SEED)
    rows = [list(ARMS)]
    for _ in range(2):
        seq = list(permutations(ARMS))
        rng.shuffle(seq)
        rows.extend(map(list, seq))
    return rows


def validate(v, arm, audit, plan):
    n = SIZES[plan["tier"]]
    require(v["arm"] == arm and v["cpus"] == plan["host"]["cpus"] and v["restored"] is True, "role")
    require(v["binary"] == (plan["binary"] if arm == "current" else None), "binary")
    require(v["versions"] == VERSIONS, "packages")
    require(type(v["rss_kib"]) is int and v["rss_kib"] > 0, "RSS")
    require(set(v["clocks"]) == {"job", "legend", "count"}, "tasks")
    for task, pair in v["clocks"].items():
        require(
            set(pair) == ({"wall", "cpu", "batch"} if task == "count" else {"wall", "cpu"}),
            "clock names",
        )
        require(all(type(t) is int and t > 0 for t in pair.values()), "clocks")
    times = max(1, 524288 // n)
    require(v["clocks"]["count"]["batch"] == times, "batch")
    stages = v["calls"]
    if arm == "current" and audit:
        draw, layout, total = stages
        require(draw.get(OPEN, 0) >= 2 and draw.get(PACKED, 0) == 2, "PNG dispatch")
        require(layout.get(OPEN, 0) > draw[OPEN] and layout.get(PACKED, 0) == 3, "legend dispatch")
        require(total == {PACKED: 3, OPEN: layout[OPEN] + 10 * times}, "count dispatch")
    else:
        require(stages == [{}, {}, {}], "instrumentation")


def main(out, tier, path):
    require(sha(path) == INPUT, "input file")
    (binary,) = (out / "site/rastropy").glob("_native*.so")
    (wheel,) = (out / "wheels").glob("*.whl")
    plan = dict(
        tier=tier,
        job=os.environ.get("GITHUB_RUN_ID"),
        host=host(),
        binary=sha(binary),
        wheel=sha(wheel),
        sources=sources(),
        input=INPUT,
        seed=SEED,
    )
    groups = []
    expected = None
    for i, order in enumerate(schedule()):
        samples = {}
        for arm in order:
            env = dict(
                os.environ,
                PYTHONPATH=str(ROOT)
                if arm != "current"
                else os.pathsep.join([str(out / "site"), str(ROOT)]),
            )
            file = out / (arm + ".png")
            cmd = [
                sys.executable,
                "-sB",
                str(HERE / "visit.py"),
                str(path),
                str(SIZES[tier]),
                arm,
                str(file) if i == 0 else "",
            ]
            v = json.loads(subprocess.check_output(cmd, env=env))
            validate(v, arm, i == 0, plan)
            state = v.pop("state")
            if expected is None:
                expected = state
            require(state == expected, "scientific products")
            if i == 0:
                require(sha(file) == state["png"], "saved PNG")
            v["digest"] = digest(state)
            samples[arm] = v
            print(tier, i, arm, v["clocks"]["job"]["wall"] / 1e9, flush=True)
        groups.append(dict(index=i, order=order, samples=samples))
        tmp = out / "report.tmp"
        tmp.write_bytes(canonical(dict(plan=plan, state=expected, rounds=groups)))
        tmp.replace(out / "report.json")
    require(sha(path) == INPUT and sources() == plan["sources"], "changed inputs")


def canonical(x):
    return (json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
