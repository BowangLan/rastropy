"""Fixed experiment design and per-round checks for the new distance scopes."""

from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development280 import design as prior

HERE = Path(__file__).resolve().parent
COMPRESSED = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"
Z = "b699471479c3828f3e01c269e1e4606c605614d8617b0271dabd8feed2364d98"
INPUT = {"lens": prior.NOTEBOOK, "desi": prior.DRAWS, "all": prior.DRAWS, "sdss": Z}
CASES = {**prior.CASES, "sdss": {"medium": 1024, "large": 16384, "super": 105783}}
SCOPED = prior.ROUTED
SCALES = ("h", "hubble_distance", "hubble_time")
QUERIES = ("angular_diameter_distance", "angular_diameter_distance_z1z2")
WRAPPERS = ("_hubble_scales.py", "_lensing_distances.py", "_flat_distance.py", "_flat_models.py")
GRID = "lenstronomy.CosmoInterp.comoving_distance"
MODEL = "cosmology.FlatLambdaCDM.__init__"


def sources():
    paths = (
        HERE / "protocol.py",
        HERE / "driver.py",
        HERE / "worker.py",
        HERE / "measure.sh",
        ROOT / "benchmarks/prepare_sdss_dr7.py",
        prior.HERE / "lens.json",
    )
    return {**prior.sources(), **{str(p.relative_to(ROOT)): sha(p) for p in paths}}


def dispatch(task, n, arm):
    if arm not in SCOPED:
        return {}
    counters = {}
    if task != "sdss":
        counters[MODEL + ":astropy:first model"] = 1
        counters[MODEL + ":rust:flat model"] = n - 1
    if task in ("lens", "sdss"):
        counters[GRID + ":rust:"] = n - 1 if task == "lens" else 1
    if arm == "current":
        if task != "sdss":
            for field in ("hubble_distance",) if task == "lens" else SCALES:
                counters[f"cosmology.FLRW.{field}:astropy:first access"] = 1
                counters[f"cosmology.FLRW.{field}:rust:"] = n - 1
        if task in ("lens", "sdss"):
            counts = (12 * (n - 1), 3 * (n - 1)) if task == "lens" else (n, n)
            for method, count in zip(QUERIES, counts, strict=True):
                counters[f"lenstronomy.CosmoInterp.{method}:rust:"] = count
    return counters


def check(entry, plan, arm, gate, stock, first):
    task = plan["task"]
    scoped = arm in SCOPED
    build = plan["build"]
    require(
        entry["task"] == task
        and entry["arm"] == arm
        and entry["gate"] is gate
        and entry["native"] == (build["native"] if scoped else None)
        and entry["wrappers"] == (build["wrappers"] if scoped else None)
        and entry["input"] == INPUT[task]
        and entry["versions"] == first["versions"]
        and entry["cpus"] == plan["host"]["cpus"]
        and set(entry["rows"]) == set(CASES[task]),
        "process identity",
    )
    rss = 0
    for key, n in CASES[task].items():
        row = entry["rows"][key]
        require(
            row["result"] == stock["rows"][key]["result"] == first["rows"][key]["result"],
            f"{arm} {key} scientific outputs changed",
        )
        require(
            row["restored"] is True and row["calls"] == (dispatch(task, n, arm) if gate else {}),
            f"{arm} {key} restoration or dispatch {row['calls']}",
        )
        for field in ("rss_kib", "cpu_ns", "wall_ns"):
            require(type(row[field]) is int and row[field] > 0, field)
        require(row["rss_kib"] >= rss, "high water marks")
        rss = row["rss_kib"]
        expected = None
        if scoped and task in ("lens", "sdss"):
            expected = dict(hits=n - 1 if task == "lens" else 1, fallbacks=0, restored=True)
        require(row["grid"] == expected, "distance grid count")
        if task == "lens":
            require(
                len(row["phases"]) == 3
                and sum(row["phases"]) == row["wall_ns"]
                and all(type(t) is int and t > 0 for t in row["phases"]),
                "notebook phases",
            )
            if gate:
                require(
                    row["trace"] == first["rows"][key]["trace"] and row["trace"]["count"] == n - 1,
                    "grid trace",
                )
            else:
                require(row["trace"] == {}, "timed trace")
        else:
            require(row["result"]["draws"] == n and row["result"]["warnings"] == [], "draws")
            require(type(row["numpy_ns"]) is int and row["numpy_ns"] > 0, "vector method")
