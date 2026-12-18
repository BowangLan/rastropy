"""Interleave four fresh processes per round. Reuse the published M17 scientific observer."""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from benchmarks import m17
from docs.benchmarks.development275.schedule import ROOT, SEED, host, require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development352 import run as earlier
from docs.benchmarks.development352.run import ARMS, builds, expected, schedule

HERE = Path(__file__).resolve().parent
PRIOR = "53787be0bad7002992ac2bf1d0bcb550864cad1c"
FILES = (
    *earlier.FILES,
    "rust/src/display.rs",
    "src/rastropy/_image_rendering.py",
    ".github/workflows/m17-colors.yml",
    *(
        "docs/benchmarks/development356/" + k
        for k in ("run.py", "worker.py", "measure.sh", "METHOD.md")
    ),
)


def sources():
    return {name: sha(ROOT / name) for name in FILES}


def validate(row, arm, gate, plan):
    require(row["arm"] == arm, "arm")
    current = arm == "current"
    guide = plan["tier"] == "super"
    render = row["render"]
    saves = render["saves"]
    calls = row["calls"]
    status = row["status"].copy()
    if current:
        require(status.pop("rendering") is True, "render binding")
    if current and gate and guide:
        require(
            calls[:2]
            == [
                ["matplotlib.Colorizer.to_rgba", "rust", "float", 16],
                ["matplotlib.Colormap", "rust", "float", 2],
            ],
            "full image dispatch",
        )
        calls = calls[2:]
    # Both accelerated arms use the original bounded mapping configuration.
    role = "current" if arm == "previous" else arm
    earlier.validate(dict(row, calls=calls, status=status, arm=role), role, gate, plan)
    clocks = row["clocks"]
    require(
        set(saves) == ({"png", "svg", "pdf"} if guide else set())
        and all(type(t) is int and t > 0 for t in saves.values())
        and sum(saves.values()) + sum(clocks["stages"]) < clocks["wall"],
        "export clocks",
    )
    require(
        type(render["wall"]) is int
        and render["wall"] > 0
        and type(render["peak"]) is int
        and render["peak"] >= clocks["rss_kib"],
        "palette clock",
    )
    method = "matplotlib.Colorizer.to_rgba" if current else "matplotlib.Colormap"
    require(
        render["calls"] == ([[method, "rust", "float", 1]] if gate and role == "current" else []),
        "palette dispatch",
    )


def run(out, tier):
    require(tier in m17.TIERS and platform.python_version() == "3.12.16" and __debug__, "runtime")
    m17.prepare(out / "inputs", False)
    plan = dict(
        host=host(),
        tier=tier,
        baseline_parent=PRIOR,
        run=os.environ.get("GITHUB_RUN_ID"),
        digest=expected(tier),
        seed=SEED,
        sources=sources(),
        builds=builds(out),
    )
    require(plan["builds"]["previous"] == plan["builds"]["current"], "different builds")
    record = dict(plan=plan, rounds=[])
    rgba = None
    for i, order in enumerate(schedule()):
        entries = {}
        for arm in order:
            site = out / "site"
            env = dict(
                os.environ,
                PYTHONPATH=os.pathsep.join([str(site), str(ROOT)])
                if arm in ARMS[2:]
                else str(ROOT),
            )
            raw = subprocess.check_output(
                [
                    sys.executable,
                    "-sB",
                    str(HERE / "worker.py"),
                    str(site),
                    str(out / "inputs"),
                    arm,
                    tier,
                    str(int(i == 0)),
                ],
                env=env,
                cwd=ROOT,
            )
            row = json.loads(raw)
            validate(row, arm, i == 0, plan)
            if rgba is None:
                rgba = row["render"]["digest"]
            require(row["render"]["digest"] == rgba, "palette bytes")
            if i and arm in ARMS[2:]:
                require(
                    row["status"] == record["rounds"][0]["entries"][arm]["status"],
                    "different bounded pixel count",
                )
            entries[arm] = row
            print(i, arm, round(row["clocks"]["wall"] / 1e9, 3), flush=True)
        record["rounds"].append(dict(index=i, order=order, entries=entries))
        (out / "run.tmp").write_bytes(canonical(record) + b"\n")
        (out / "run.tmp").replace(out / "run.json")
    require(
        sources() == plan["sources"] and builds(out) == plan["builds"] and host() == plan["host"],
        "drift",
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
