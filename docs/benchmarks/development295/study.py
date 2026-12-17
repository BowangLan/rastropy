"""Inputs and acceptance criteria shared by the archived and fresh studies."""

from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.development280.design import ARMS, ROUTED
from docs.benchmarks.development289.study import CASES, CHAINS, KDE, LENS

HERE = Path(__file__).resolve().parent
WRAPPERS = (
    "_flat_models.py",
    "_flat_distance.py",
    "_lensing_distances.py",
    "_lens_predictions.py",
    "_hubble_scales.py",
    "_lensing_kde.py",
)
STATIC = (
    "docs/benchmarks/development264/lensing/replay.py",
    "docs/benchmarks/development275/consumer/chain.py",
    "docs/benchmarks/development275/consumer/uv.lock",
    "docs/benchmarks/development275/consumer/pyproject.toml",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development280/design.py",
    "docs/benchmarks/development281/protocol.py",
    "examples/lens_posterior.py",
    "examples/lens_predictions.py",
    "docs/benchmarks/development289/study.py",
    *(
        f"docs/benchmarks/development295/{name}"
        for name in ("METHOD.md", "study.py", "measure.sh", "worker.py", "driver.py")
    ),
)
SOURCES = (
    *STATIC,
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/lensing_kde.rs",
    "rust/src/short_stack_mad.rs",
    "rust/src/distance_scales.rs",
    "rust/src/flat_distance.rs",
    "src/rastropy/_config.py",
    "src/rastropy/__init__.py",
    *(f"src/rastropy/{p}" for p in WRAPPERS),
)


def schedule():
    return [list(ARMS), *orders(ARMS, 2)]


def check(task, arm, row, seen, gate, binary):
    is_book = task == "notebook"
    scoped = arm in ROUTED
    require(row["arm"] == arm and row["task"] == task and row["gate"] is gate, "wrong visit")
    require(row["native"] == (binary if scoped else None), "binary")
    require(row["versions"] == seen["versions"] and row["cpus"] == seen["cpus"], "runtime")
    require(row["input"] == CASES[task][2], "input")
    require(row["result"] == seen["result"], "changed observations")
    require(
        all(type(row[k]) is int and row[k] > 0 for k in ("cpu", "wall", "rss")), "resource counters"
    )
    require(
        len(row["phases"]) == (3 if is_book else 2)
        and all(type(v) is int and v > 0 for v in row["phases"])
        and sum(row["phases"]) == row["wall"],
        "phases",
    )
    require(row["restored"] is True, "binding leak")
    require(row["trace"] == (seen["trace"] if gate else {}), "likelihood trace")
    grids = 17939 if is_book else 32
    expected = 53817 if is_book else 32
    if gate:
        if is_book:
            require(row["trace"]["count"] == grids, "ordered grid trace length")
        for key in ("predictions", "likelihood"):
            require(row["trace"][key]["count"] == expected, key)
    grid = dict(hits=grids, fallbacks=0, restored=True) if scoped else None
    require(row["grid"] == grid, "grid dispatch")
    calls = row["calls"]
    if not scoped or not gate:
        require(calls == {}, "unscoped or timed audit")
        return
    prepared = 3 if is_book else 1
    reused = 17939 if is_book else 31
    wanted = {
        "cosmology.FLRW.hubble_distance:astropy:first access": 1,
        "cosmology.FLRW.hubble_distance:rust:": reused,
        "cosmology.FlatLambdaCDM.__init__:astropy:first model": 1,
        "cosmology.FlatLambdaCDM.__init__:rust:flat model": reused,
        "lenstronomy.CosmoInterp.comoving_distance:rust:": grids,
        KDE + ":rust:prepare": prepared,
        KDE + ":rust:reuse": expected - prepared,
    }
    if arm == "previous":
        prefix = "lenstronomy.CosmoInterp.angular_diameter_distance"
        wanted[prefix + ":rust:"] = 4 * expected
        wanted[prefix + "_z1z2:rust:"] = expected
    else:
        wanted["hierarc.LensLikelihood.lens_log_likelihood:rust:flat distance grid"] = expected
    require(calls == wanted, f"dispatch {calls}")
    require(seen["result"]["warnings"] == [], "warning")


def manifest():
    return {f: sha(ROOT / f) for f in SOURCES}


if __name__ == "__main__":
    import sys

    name, file, expected, _ = CASES[sys.argv[1]]
    print(LENS if name is None else CHAINS + file, file, expected)
