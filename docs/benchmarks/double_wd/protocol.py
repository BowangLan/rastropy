"""Fixed inputs and process assignments. No published periods in worker coordinates."""

import os
import platform
import sys
from importlib import metadata
from pathlib import Path
from zipfile import ZipFile

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods

from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, canonical, digest

HERE = Path(__file__).resolve().parent
FREEZE = "957af31850d0eeae73df183a510740ee75daaee6"
SAMPLE = "8d5d7314eaf46132b120c0b13a6435e264b7788a0740e39494ac89b51fbcf026"
WHEEL = "8941a144101c3d65a2e0ad97647442e661bc533349b17139bfdb07ea907bac8a"
NATIVE = "8193eee893ee9a8feb9683cccbdbdc824fd35220affabeaf9d73c5f5d2f3fb8d"
STACK = "0a3facdb48fd488e5f7eb3a666278ec3438d7774c2915e86e760ed52cf83dbcd"
STARS = (
    "J0221+1710",
    "J0238+0933",
    "J0720+6439",
    "J1110+7445",
    "J1356+5705",
    "J1758+7642",
    "J2249+0117",
)
YEARS = (2019, 2023)
FILES = (
    "uv.lock",
    "pyproject.toml",
    ".github/workflows/double-wd.yml",
    "examples/double_wd_search.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/eclipse_grid/study.py",
    *(
        f"docs/benchmarks/double_wd/{n}"
        for n in (
            "METHOD.md",
            "TIMING.md",
            "protocol.py",
            "worker.py",
            "run.py",
            "measure.sh",
            "audit.py",
            "observations.csv.xz",
        )
    ),
)


def plan(shard):
    """Within a job both datasets get a block, in alternating order across jobs."""
    require(type(shard) is int and 0 <= shard < len(STARS), "source assignment")
    rows = orders(ARMS, 3, extra_pair=True)
    years = YEARS if shard % 2 == 0 else YEARS[::-1]
    return [
        dict(star=STARS[shard], through=y, arm=a)
        for j, y in enumerate(years)
        for a in rows[2 * shard + j]
    ]


def machine():
    flags = next(
        line for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("flags")
    ).split()
    return host() | {"flags": [v for v in ("avx2", "fma", "avx512f") if v in flags]}


def isolated():
    return not any(name.split(".", 1)[0] == "rastropy" for name in list(sys.modules))


def runtime(wheel, arm):
    """Check both installations without importing the accelerator on a stock pass."""
    require(arm in ARMS and isolated() and __debug__, "worker isolation")
    require("RASTROPY_DISABLE_ACCELERATION" not in os.environ, "regular dispatch")
    require(sha(HERE / "observations.csv.xz") == SAMPLE, "frozen photometry")
    require(sha(wheel) == WHEEL, "wheel identity")
    root = Path(sys.prefix).resolve()
    dist = metadata.distribution("rastropy")
    with ZipFile(wheel) as package:
        names = [n for n in package.namelist() if not n.endswith(".dist-info/RECORD")]
        require(len(set(names)) == len(names) == 179, "wheel inventory")
        for n in names:
            path = Path(dist.locate_file(n)).resolve()
            require(path.is_relative_to(root) and path.read_bytes() == package.read(n), n)
    stack = dict(
        versions=[platform.python_version(), astropy.__version__, np.__version__],
        modules={
            mod.__name__: sha(Path(mod.__file__))
            for mod in (core, _impl, methods, np._core._multiarray_umath)
        },
    )
    require(digest(canonical(stack)) == STACK, "reference machine code")
    api = None
    if arm not in REFERENCE:
        import rastropy as api
        from rastropy import _native

        path = Path(_native.__file__).resolve()
        require(path.is_relative_to(root) and sha(path) == NATIVE, "native extension")
        require(
            Path(api.__file__).resolve()
            == Path(dist.locate_file("rastropy/__init__.py")).resolve(),
            "dispatch package",
        )
    return api, dict(wheel=WHEEL, files=len(names), stack=stack, native=NATIVE if api else None)


def sources():
    return {name: sha(ROOT / name) for name in FILES}
