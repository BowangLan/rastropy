"""Build a Galactic position catalog from ZTF DR24 paired sky measurements."""

import gc
import hashlib
import importlib
import json
import os
import resource
import sys
import time
import types
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pyarrow
import pyarrow.parquet as pq
from astropy import units as u
from astropy.coordinates import SkyCoord

from docs.benchmarks.development275.schedule import ROOT, host, require, sha

HERE = Path(__file__).resolve().parent
BASE = "8fd4ce2fba2eae8a90cf8d4f220a3f8385196bdc"
INPUT = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"
SIZES = {"medium": 16384, "large": 131072, "super": 899259}
ARMS = ("stock", "repeat", "prior", "current")
ORDERS = ("ABDC", "BCAD", "CDBA", "DACB", "BDCA", "DABC", "ACDB", "CBAD")
FILES = (
    ".github/workflows/ztf-quantities.yml",
    "docs/benchmarks/development275/schedule.py",
    "rust/src/lib.rs",
    "rust/src/quantity.rs",
    "src/rastropy/_quantity_scope.py",
    "src/rastropy/_config.py",
    "src/rastropy/__init__.py",
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
)


def sources():
    paths = [ROOT / k for k in FILES] + [
        HERE / k for k in ("measure.py", "measure.sh", "METHOD.md")
    ]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def install(prior):
    """Import the two releases under different names without changing Astropy."""
    import rastropy._quantity_scope as current

    pkg = types.ModuleType("prior_rastropy")
    pkg.__path__ = [str(prior / "rastropy")]
    sys.modules[pkg.__name__] = pkg
    old = importlib.import_module("prior_rastropy._quantity_scope")
    require(current.Quantity is old.Quantity is u.Quantity, "class identity")
    require(current._native is not old._native, "distinct binaries")
    for mod in (current, old):
        require(mod._native.build_info()["profile"] == "release", "release extension")
    return {"prior": old, "current": current}


def order(slot):
    paired = [ARMS[ord(letter) - 65] for letter in ORDERS[slot]]
    paired.insert(0 if slot % 2 else 4, "array")
    return paired


def tick():
    return time.perf_counter_ns(), time.process_time_ns()


def elapsed(start):
    return [now - then for now, then in zip(tick(), start, strict=True)]


def fingerprint(x):
    return [x.dtype.str, list(x.shape), hashlib.sha256(np.asarray(x).tobytes()).hexdigest()]


def read(path, n):
    with pq.ParquetFile(path) as f:
        require(f.metadata.num_rows == SIZES["super"], "row count")
        group = next(
            f.iter_batches(batch_size=n, columns=["objectid", "objra", "objdec"], use_threads=False)
        )
    ids, lon, lat = [a.to_numpy(zero_copy_only=True) for a in group.columns]
    return ids, np.column_stack((lon, lat))


def bindings():
    return vars(u.Quantity)["__new__"], u.Quantity.__array_function__


def visit(path, n, arm, modules, audit):
    gc.collect()
    module = modules.get(arm)
    trace = None
    if audit and module:
        trace = importlib.import_module(module.__package__ + "._config").capture_dispatch()
    original = bindings()
    with warnings.catch_warnings(record=True) as log, trace or nullcontext({}) as events:
        warnings.simplefilter("always")
        start = tick()
        ids, degree = read(path, n)
        source = u.Quantity(degree, u.deg)
        measurements = source if arm == "array" else list(source)
        ready = elapsed(start)
        before = tick()
        if arm == "array":
            values = measurements.to(u.rad)
        else:
            with module.QuantityScope() if module else nullcontext() as scope:
                values = u.Quantity(measurements, unit=u.rad)
        collect = elapsed(before)
        sky = SkyCoord(values[:, 0], values[:, 1], frame="icrs").galactic
        total = elapsed(start)
    require(original == bindings(), "scope restoration")
    if module:
        require(scope.accepted == 1 and scope.restored, "collection path")
    require(ids.shape == (n,) and degree.shape == (n, 2), "catalog shape")
    require(np.all((degree[:, 0] >= 0) & (degree[:, 0] < 360)), "longitude")
    require(np.all(np.abs(degree[:, 1]) <= 90), "latitude")
    require(type(values) is u.Quantity and values.unit is u.rad, "rad")
    require(values.dtype == degree.dtype == np.float32, "precision")
    require(not np.shares_memory(values, source), "isolated output")
    require(source.unit is u.deg and source.value.tobytes() == degree.tobytes(), "source")
    if arm != "array":
        require(len(measurements) == n, "objects")
        for i in (0, n // 2, n - 1):
            require(measurements[i].unit is u.deg, "source unit")
            require(measurements[i].value.tobytes() == degree[i].tobytes(), "source row")
    state = dict(
        ids=fingerprint(ids),
        degree=fingerprint(degree),
        values=fingerprint(values),
        flags=values.flags.num,
        strides=values.strides,
        base=type(values.base).__name__,
        frame=sky.frame.name,
        longitude=fingerprint(sky.l.deg),
        latitude=fingerprint(sky.b.deg),
        warnings=[[w.category.__name__, str(w.message)] for w in log],
    )
    return dict(
        arm=arm,
        clocks=dict(ready=ready, collect=collect, total=total),
        state=state,
        calls={"|".join(k): v for k, v in events.items()},
        process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def cycle(path, n, modules, slot, audit):
    result = [visit(path, n, arm, modules, audit) for arm in order(slot)]
    reference = next(r["state"] for r in result if r["arm"] == "stock")
    for row in result:
        require(row["state"] == reference, "observed state " + row["arm"])
    return result


def main(path, prior, output, slot):
    require(sha(path) == INPUT and 0 <= slot < 8, "input and slot")
    modules = install(prior)
    report = dict(
        host=host(),
        job=os.environ.get("GITHUB_RUN_ID"),
        slot=slot,
        sources=sources(),
        base=BASE,
        versions=[astropy.__version__, np.__version__, pyarrow.__version__],
        builds={
            k: dict(native=sha(Path(m._native.__file__)), wrapper=sha(Path(m.__file__)))
            for k, m in modules.items()
        },
        input=INPUT,
        records={},
    )
    for tier, n in SIZES.items():
        for phase in ("warm", "timed"):
            samples = cycle(path, n, modules, slot, phase == "warm")
            report["records"][tier + "-" + phase] = samples
            print(tier, phase, [r["clocks"]["collect"][0] for r in samples], flush=True)
    require(sha(path) == INPUT and sources() == report["sources"], "changed files")
    output.write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main(*(Path(s).resolve() for s in sys.argv[1:4]), int(sys.argv[4]))
