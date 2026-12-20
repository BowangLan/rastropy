"""Fixed inputs and controls for the DR24 angle-list experiment."""

from pathlib import Path

from docs.benchmarks.development275.schedule import require
from examples.ztf_angle_lists import SIZES

HERE = Path(__file__).resolve().parent
TASKS = tuple(SIZES)
FILE = "ztf-dr24-npix558.parquet"
SHA = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"
SELECTED = {"medium": 12_799, "large": 41_131, "super": 420_574}
ARMS = ("stock", "control", "array", "current")
CASES = ("positions", "catalog", "table")
BLOCKS = {"medium": 6, "large": 5, "super": 4}
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/angle_lists.rs",
    "rust/src/quantity.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/__main__.py",
    "src/rastropy/_angle_scope.py",
    "src/rastropy/_coordinate_text.py",
    "src/rastropy/_quantity_scope.py",
    "src/rastropy/coordinates/__init__.py",
    "src/rastropy/coordinates/_batch.py",
    "src/rastropy/coordinates/_angle_lists.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "examples/ztf_angle_lists.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development361/study.py",
    "docs/benchmarks/development361/reference.py",
    "docs/benchmarks/development361/reference.json",
    "docs/benchmarks/development361/run.py",
    "docs/benchmarks/development361/measure.sh",
    "docs/benchmarks/development361/METHOD.md",
    ".github/workflows/angle-lists.yml",
)


def expected(case, arm):
    require(case in CASES and arm in ARMS, "case or arm")
    if arm != "current":
        return {}
    if case == "table":
        return {"coordinates.Angle|rust|angle list": 1}
    return {
        "coordinates.Longitude|rust|numeric list": 1,
        "coordinates.Latitude|rust|numeric list": 1,
    }
