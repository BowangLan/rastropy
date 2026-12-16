"""Inputs and acceptance criteria shared by the archived and fresh studies."""

from pathlib import Path

from docs.benchmarks.development264.lensing.replay import NOTEBOOK
from docs.benchmarks.development275.schedule import ROOT, orders, require, sha
from docs.benchmarks.development280.design import ARMS, ROUTED
from docs.benchmarks.development281.protocol import dispatch

HERE = Path(__file__).resolve().parent
BASE = "https://raw.githubusercontent.com/"
CHAINS = (
    BASE + "shsuyu/H0LiCOW-public/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains/"
)
LENS = (
    BASE + "lenstronomy/lenstronomy-tutorials/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/"
    "Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb"
)
CASES = {
    "notebook": (None, "lens.ipynb", NOTEBOOK, 10000),
    "medium": (
        "J1206",
        "J1206_final.csv",
        "bda60de628658ec43e95a812b8c43b9003acc51ede2b8fb745ce1b3c0acb8dab",
        67570,
    ),
    "large": (
        "RXJ1131",
        "RXJ1131_AO+HST_Dd_Ddt.dat",
        "9183ff074f0d514dd12c3a3dd94a0a5dc60f96447a21084ff10d67147822f96d",
        500000,
    ),
    "super": (
        "PG1115",
        "PG1115_AO+HST_Dd_Ddt.dat",
        "4f88ce31b7e0c33aee8cc618e8dabd3c2c6fc1e7f458d221a1e11cb5b848091d",
        3626960,
    ),
}
KDE = "lenstronomy.KDELikelihood.logLikelihood"
WRAPPERS = (
    "_flat_models.py",
    "_flat_distance.py",
    "_lensing_distances.py",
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
    *(
        f"docs/benchmarks/development289/{name}"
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
    if gate and is_book:
        require(
            row["trace"]["count"] == 17939 and row["trace"]["likelihood"]["count"] == 53817,
            "ordered trace length",
        )
    grid = dict(hits=17939, fallbacks=0, restored=True) if scoped and is_book else None
    require(row["grid"] == grid, "grid dispatch")
    calls = row["calls"]
    if not scoped or not gate:
        require(calls == {}, "unscoped or timed audit")
        return
    base = {k: v for k, v in calls.items() if not k.startswith(KDE + ":")}
    if is_book:
        require(base == dispatch("lens", 17940, "current"), "notebook distance dispatch")
    else:
        require(
            base
            == {
                k: v
                for k, v in dispatch("desi", 32, "current").items()
                if ".h:" not in k and ".hubble_time:" not in k
            },
            "scan dispatch",
        )
    density = {k: v for k, v in calls.items() if k not in base}
    if arm == "previous":
        require(not density, "previous uses KDE")
    else:
        expected = 53817 if is_book else 32
        require(
            density.get(KDE + ":rust:prepare") == (3 if is_book else 1)
            and density.get(KDE + ":rust:reuse", 0) >= expected * 0.99 - (3 if is_book else 1)
            and set(density)
            <= {KDE + ":rust:prepare", KDE + ":rust:reuse", KDE + ":lenstronomy:reference"}
            and sum(density.values()) == expected,
            "density dispatch",
        )


def manifest():
    return {f: sha(ROOT / f) for f in SOURCES}


if __name__ == "__main__":
    import sys

    name, file, expected, _ = CASES[sys.argv[1]]
    print(LENS if name is None else CHAINS + file, file, expected)
