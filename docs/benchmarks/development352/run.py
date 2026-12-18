"""Interleave four fresh processes per round. Reuse the published M17 scientific observer."""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from benchmarks import m17
from docs.benchmarks.development275.schedule import ROOT, SEED, host, orders, require, sha
from docs.benchmarks.development285.run import canonical
from docs.benchmarks.development291.observe import reference

HERE = Path(__file__).resolve().parent
PRIOR = "4375feaeb7378032a049db19d4c37957b5889d6c"
ARMS = ("stock", "control", "previous", "current")
VERSIONS = dict(
    astropy="7.2.4",
    matplotlib="3.11.2",
    numpy="2.5.5",
    pyerfa="2.0.1.5",
    pyvo="1.10.0",
    reproject="0.21.0",
    scipy="1.18.1",
    shapely="2.2.0",
)
FILES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/geometry.rs",
    "rust/src/short_stack_mad.rs",
    "rust/src/wcs_roundtrip.rs",
    "src/rastropy/__init__.py",
    "rust/src/wcs_sample.rs",
    "rust/src/wcs_cache.rs",
    "src/rastropy/wcs/_mapping.py",
    "src/rastropy/wcs/_sample.py",
    "src/rastropy/wcs/_grid.py",
    "src/rastropy/wcs/_header.py",
    "src/rastropy/wcs/_reuse.py",
    "benchmarks/m17.py",
    ".github/workflows/m17-roundtrip.yml",
    *(
        "docs/benchmarks/development" + p
        for p in (
            "269/consumer/uv.lock",
            "269/consumer/pyproject.toml",
            "269/inputs.json",
            "275/schedule.py",
            "285/run.py",
            "286/run.py",
            "290/run.py",
            "291/observe.py",
            "352/worker.py",
            "352/run.py",
            "352/measure.sh",
            "352/METHOD.md",
        )
    ),
)


def schedule():
    return [list(ARMS), *orders(ARMS, 2)]


def sources():
    return {name: sha(ROOT / name) for name in FILES}


def builds(folder):
    result = {}
    for arm in ARMS[2:]:
        base = folder / "site" / "rastropy"
        (lib,) = base.glob("*.so")
        (wheel,) = (folder / "wheels").glob("*.whl")
        result[arm] = dict(
            binary=sha(lib),
            wheel=sha(wheel),
            wrapper=sha(base / "wcs/_mapping.py"),
            sampler=sha(base / "wcs/_sample.py"),
        )
    return result


def expected(tier):
    return m17.digest(canonical(reference(tier)["mosaic"]))


def validate(row, arm, gate, plan):
    tier = plan["tier"]
    n = m17.TIERS[tier]
    passes = 3 if n == 8 else 2
    hits = n * (passes - 1)
    require(
        row["arm"] == arm
        and row["trace"] is gate
        and row["cpus"] == plan["host"]["cpus"]
        and row["restored"] is True
        and row["packages"] == VERSIONS,
        "worker identity",
    )
    require(row["digest"] == plan["digest"], "scientific record")
    b = plan["builds"].get(arm, {})
    require(row["binary"] == b.get("binary") and row["wrapper"] == b.get("wrapper"), "binary")
    clocks = row["clocks"]
    require(len(clocks["stages"]) == passes and sum(clocks["stages"]) <= clocks["wall"], "passes")
    for t in [clocks[k] for k in ("wall", "cpu", "rss_kib")] + clocks["stages"]:
        require(type(t) is int and t > 0, "timing or memory")
    route = clocks["route"]
    if arm in ARMS[:2]:
        require(route is None and row["status"] == {} and not row["calls"], "stock paths")
        return
    require(
        row["status"].keys() == {"bound", "fused", "bounded"}
        and row["status"]["bound"] is True
        and row["status"]["fused"] == hits,
        "fused dispatch",
    )
    bounded = row["status"]["bounded"]
    require(
        type(bounded) is int
        and (500_000 * n <= bounded <= 700_000 * n if arm == "current" else bounded == 0),
        "bounded pixels",
    )
    require(0 < route["peak_bytes"] <= 256 * 2**20, "budget")
    require(
        route
        == dict(
            hits=hits,
            misses=n,
            projected=n,
            stores=n,
            parallel=0,
            max_partitions=1,
            sampled=n * passes,
            sample_fallbacks=0,
            retained_bytes=0,
            evictions=0,
            fallbacks=0,
            restored=True,
            peak_bytes=route["peak_bytes"],
        ),
        "route mismatch",
    )
    label = "reproject.pixel_to_pixel_with_roundtrip"
    require(
        row["calls"]
        == (
            [
                ["reproject.map_coordinates", "rust", "bilinear", n * passes],
                *([[label, "rust", "bounded roundtrip", n]] if arm == "current" else []),
                [label, "rust", "repeated mapping", hits],
                [label, "rust", "tiled mapping", n],
                ["wcs.init", "rust", "image", 80 if n == 8 else n * 3],
            ]
            if gate
            else []
        ),
        "dispatch trace",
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
            if i and arm == "current":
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
