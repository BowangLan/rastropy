"""Public inputs and fixed decisions for the projected-pixel study."""

from pathlib import Path

from benchmarks.m17 import manifest
from docs.benchmarks.development264.radio.replay import SOURCES as RADIO
from docs.benchmarks.development275.schedule import require
from examples.legacy_pixel_scales import CATALOG, SIZES

HERE = Path(__file__).resolve().parent
TASKS = ("sky", "map", *SIZES)
BASS = "70f7ed15b0356de3fac65d10bbeaab8b989baa89106c469ad70e2b32505f2cd1"
BATCH = {
    "select": 512,
    "scales": 8192,
    "area": 512,
    "units": 512,
    "sky_scales": 512,
    "cached": 256,
    "mosaic": 4,
    "catalog": 1,
}
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/wcs_axes.rs",
    "rust/src/wcs_components.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_frame_copy.py",
    "src/rastropy/_wcs_components.py",
    "src/rastropy/wcs/__init__.py",
    "src/rastropy/wcs/utils.py",
    "src/rastropy/wcs/_axes.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "examples/legacy_pixel_scales.py",
    "benchmarks/m17.py",
    "docs/benchmarks/development264/radio/replay.py",
    "docs/benchmarks/development269/inputs.json",
    "docs/benchmarks/development269/consumer/pyproject.toml",
    "docs/benchmarks/development269/consumer/uv.lock",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development360/study.py",
    "docs/benchmarks/development360/run.py",
    "docs/benchmarks/development360/measure.sh",
    "docs/benchmarks/development360/METHOD.md",
    ".github/workflows/wcs-pixels.yml",
)


def inputs(task):
    require(task in TASKS, "task")
    if task in SIZES:
        return {CATALOG: BASS}
    if task == "map":
        return {"hhli.fits": RADIO["hhli.fits"]}
    m = manifest()
    tiles = {k: v["sha256"] for k, v in m.items() if k.endswith(".fits.gz")}
    require(len(tiles) == 8, "2MASS")
    return {"hi4pi.fits": RADIO["hi4pi.fits"], **tiles}


def arms(task):
    return ("stock", "control", "array" if task in SIZES else "copies", "current")


def cases(task):
    if task in SIZES:
        return ("catalog",)
    base = ("select", "scales", "area", "units", "sky_scales")
    return (*base, "cached", "mosaic") if task == "sky" else base


def blocks(task):
    return 3 if task in SIZES else 6


def expected(task, case, arm):
    if arm == "copies" and case in ("select", "area", "sky_scales", "cached", "mosaic"):
        return {"wcs.deepcopy|python|direct initialization": 17 if case == "mosaic" else 1}
    if arm != "current":
        return {}
    if case in ("cached", "mosaic"):
        n = 8 if case == "mosaic" else 1
        return {
            "wcs.WCS.celestial|python|WCS.sub with cached components": n,
            "wcs.deepcopy|rust|celestial components": n,
            "wcs.deepcopy|python|direct initialization": n,
        }
    result = {}
    n = SIZES[task] if case == "catalog" else 1
    if case in ("select", "area", "sky_scales", "catalog"):
        result["wcs.WCS.celestial|rust|axis metadata"] = n
    if case in ("scales", "units", "sky_scales", "catalog"):
        result["wcs.proj_plane_pixel_scales|rust|column norms"] = n
    return result
