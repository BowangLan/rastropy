"""One fresh interpreter per workload, tier and role. Exclude imports and checks."""

import gc
import hashlib
import json
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import astropy.stats as stats
import numpy as np
from astropy.table import Table, groups
from astropy.utils import data, iers

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "benchmark-results/workflow256"
NATIVE = "ce1c4e9bb7ac2b302f8a9f7312e9cf27f70447ac0c273af7a0cc394bd95eb177"
INPUTS = {
    "catalog": (
        "ztf-dr24-npix558.parquet",
        "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30",
    ),
    "tiles": (
        "lfc227/ccd.037.0.fits",
        "5d0e92f0c6a5749e2a264129d1821d29f8941b09adb36ce11a8e7cf5067296c3",
    ),
}
INPUTS["map"] = INPUTS["tiles"]


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def bindings():
    methods = (
        Table.group_by,
        groups.TableGroups.aggregate,
        groups.ColumnGroups.aggregate,
        stats.biweight_location,
        stats.biweight_scale,
        stats.biweight_midvariance,
    )
    if "photutils.background.core" in sys.modules:
        bg = sys.modules["photutils.background.core"]
        methods += bg.biweight_location, bg.biweight_scale
    return methods


def run(task, tier, role, turn):
    assert __debug__ and not os.getenv("RASTROPY_DISABLE_ACCELERATION")
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    assert role in tuple("ABCDE" if task == "catalog" else "ABC")
    assert os.sched_getaffinity(0) == {1} and os.getenv("PYTHONHASHSEED") == "0"
    assert {
        os.getenv(k + "_NUM_THREADS") for k in ("OPENBLAS", "OMP", "MKL", "RAYON", "NUMEXPR")
    } == {"1"}
    assert (platform.python_version(), astropy.__version__, np.__version__) == (
        "3.12.16",
        "7.2.4",
        "2.5.5",
    )
    filename, checksum = INPUTS[task]
    path = ROOT / "benchmark-results/inputs" / filename
    assert sha(path) == checksum
    if task == "catalog":
        import catalog as recipe
        import pyarrow as extra

        assert extra.__version__ == "23.0.0"
        trial = recipe.run
    else:
        import ccd as recipe
        import photutils as extra

        assert extra.__version__ == "3.1.1"
        assert Path(extra.__file__).is_relative_to(WORK / "photutils")
        trial = getattr(recipe, task)
    before = bindings()
    r = None
    if role in ("C", "D", "E"):
        import rastropy as r
        import rastropy.table
        from rastropy import _native

        assert Path(r.__file__).is_relative_to(WORK / "wheel-install")
        assert sha(_native.__file__) == NATIVE and _native.short_stack_fp_supported()
    assert ("rastropy" in sys.modules) == (r is not None)
    header = dict(
        input=checksum,
        driver=sha(__file__),
        recipe=sha(recipe.__file__),
        native=NATIVE if r else None,
        reduction=sha(sys.modules[stats.biweight_location.__module__].__file__),
        groups=sha(groups.__file__),
        extra=extra.__version__,
        errors=np.geterr(),
        bufsize=np.getbufsize(),
        cpu=1,
    )
    gate = turn < 0
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as seen,
        r.capture_dispatch() if gate and r else nullcontext() as counts,
    ):
        warnings.simplefilter("always")
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        times, result = trial(path, tier, role, r, gate)
        cpu = time.process_time_ns() - cpu
        duration = time.perf_counter_ns() - start
    assert bindings() == before and ("rastropy" in sys.modules) == (r is not None)
    assert not seen, [(x.category, str(x.message)) for x in seen]
    return dict(
        task=task,
        tier=tier,
        role=role,
        turn=turn,
        header=header,
        wall_ns=times,
        outer_ns=duration,
        outer_cpu_ns=cpu,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        warnings=[],
        restored=True,
        dispatch={"|".join(k): v for k, v in (counts or {}).items()},
        result=result,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(run(*sys.argv[1:4], int(sys.argv[4])), sort_keys=True, allow_nan=False))
