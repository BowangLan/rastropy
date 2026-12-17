"""Archive and validate the two-wheel comparison under the original clock boundaries."""

from pathlib import Path

from docs.benchmarks.development297 import study as original

HERE = Path(__file__).resolve().parent
BEFORE = "a13bf974ec0cd4f4bd0a30e4d419d7f9255328ae"
ROOT = original.ROOT
require = original.require
sha = original.sha
schedule = original.schedule
ARMS = original.ARMS
CASES = original.CASES
STATIC = (
    *original.STATIC,
    *(
        str((HERE / name).relative_to(ROOT))
        for name in ("METHOD.md", "protocol.py", "visit.py", "driver.py", "measure.sh", "table.py")
    ),
)
SOURCES = tuple(
    dict.fromkeys(
        (
            *STATIC,
            *original.SOURCES,
            "rust/src/lens_ensemble/exp_table.rs",
            "rust/src/lens_ensemble/lanes.rs",
            "src/rastropy/THIRD_PARTY_NOTICES.txt",
        )
    )
)


def manifest():
    return {k: sha(ROOT / k) for k in SOURCES}


def check(task, arm, row, first, gate, doc):
    previous = arm == "previous"
    binary = doc["before_binary"] if previous else doc["binary"]
    original.check(task, "serial" if previous else arm, row, first, gate, binary)
    require(row["configuration"] == arm, "configuration")
    require(row["cpus"] == (doc["group"] if arm == "parallel" else doc["host"]["cpus"]), "affinity")
    if arm in ("serial", "parallel"):
        width = doc["lanes"]
        require(
            type(width) is int and width in (1, 4, 8) and row["density_lanes"] == width,
            "changed kernel width",
        )
    else:
        require(row["density_lanes"] == (1 if previous else None), "control width")
