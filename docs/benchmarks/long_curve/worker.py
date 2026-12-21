"""One fresh benchmark worker on the installed release or unmodified Astropy."""

import importlib
import importlib.metadata
import json
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

import astropy
import numpy as np
from astropy import stats
from astropy.stats import bayesian_blocks as stock

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.gaussian_pruning import challenge, million

BAYES = importlib.import_module("astropy.stats.bayesian_blocks")
WHEEL = "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c"
NATIVE = "f2a0bc58d4d4f357a201a4d10ce4f343a9c16e614db60629c1a737f177a5c5c0"
BINARY = "rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl"
BASE = "https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd"
VARIABLES = {
    "PYTHONHASHSEED": "0",
    "TZ": "UTC",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "RAYON_NUM_THREADS": "1",
}
WALL, CPU = time.perf_counter_ns, time.process_time_ns


def stamp():
    return datetime.now(timezone.utc).isoformat()


def bindings():
    return (
        BAYES.bayesian_blocks,
        stats.bayesian_blocks,
        stock,
        *(
            (getattr(BAYES, k), getattr(BAYES, k).fit, vars(getattr(BAYES, k)).get("fit"))
            for k in ("FitnessFunc", "Events", "PointMeasures", "RegularEvents")
        ),
    )


def stack():
    files = [Path(m.__file__) for m in (BAYES, np._core._multiarray_umath)]
    hashes = {p.name: sha(p) for p in files}
    require(hashes == challenge.FILES, "reference files")
    versions = [platform.python_version(), astropy.__version__, np.__version__]
    require(versions == ["3.12.16", "7.2.4", "2.5.5"], "runtime")
    return dict(versions=versions, files=hashes)


def environment():
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus) == 1, "one CPU required")
    require(all(os.environ.get(k) == v for k, v in VARIABLES.items()), "thread settings")
    raw = Path("/proc/cpuinfo").read_text()
    models = {s.split(":", 1)[1].strip() for s in raw.splitlines() if s.startswith("model name")}
    require(len(models) == 1 and platform.machine() == "x86_64", "CPU model")
    return dict(
        cpus=cpus, model=models.pop(), platform=platform.platform(), settings=VARIABLES, **stack()
    )


def release(file):
    from rastropy import _native

    require(file.name == BINARY and sha(file) == WHEEL, "public wheel")
    library = Path(_native.__file__).resolve()
    require(sha(library) == NATIVE, "native code")
    dist = importlib.metadata.distribution("rastropy")
    root = Path(sys.prefix).resolve()
    require(library.is_relative_to(root), "installed wheel required")
    source = json.loads(dist.read_text("direct_url.json"))
    require(source["url"] == f"{BASE}/{BINARY}", "wheel download")
    checked = 0
    with ZipFile(file) as z:
        for name in z.namelist():
            if name.endswith(".dist-info/RECORD"):
                continue
            path = Path(dist.locate_file(name)).resolve()
            require(
                path.is_relative_to(root) and z.read(name) == path.read_bytes(), f"installed {name}"
            )
            checked += 1
    require(
        checked == 175 and library.samefile(dist.locate_file("rastropy/" + library.name)), "package"
    )
    return dict(native=NATIVE, wheel=WHEEL, build=_native.build_info(), installed=checked)


def measure(arm, n, wheel):
    require(arm in ("A", "D", "S") and __debug__ and "rastropy" not in sys.modules, "clean worker")
    state = bindings()
    host = environment()
    executable = stock
    package = None
    if arm != "A":
        import rastropy as rt
        from rastropy.stats import bayesian_blocks as direct

        package = release(wheel)
        if arm == "D":
            executable = direct
    require(bindings() == state, "import changed bindings")

    def observe(rows):
        def called(*args, **kwargs):
            nonlocal fit
            require(fit is None, "one fit required")
            a, b = CPU(), WALL()
            if arm == "S":
                with rt.accelerate_bayesian_blocks():
                    edges = executable(*args, **kwargs)
            else:
                edges = executable(*args, **kwargs)
            c, d = WALL(), CPU()
            fit = dict(wall=c - b, cpu=d - a)
            return edges

        fit = None
        scope = rt.capture_dispatch(details=True) if package else nullcontext()
        with scope as calls:
            a, b = CPU(), WALL()
            result = million.observation(called, rows)
            c, d = WALL(), CPU()
        require(fit and bindings() == state, "changed bindings")
        if package:
            require(dict(calls) == {("stats.bayesian_blocks", "rust", "measures"): 1}, "fallback")
        else:
            require(calls is None and "rastropy" not in sys.modules, "contaminated reference")
        return dict(
            observation=result,
            fit=fit,
            full=dict(wall=c - b, cpu=d - a),
            dispatch=[[*k, v] for k, v in (calls or {}).items()],
        )

    require(million.observation(stock, 600) == observe(600)["observation"], "warmup")
    started = stamp()
    result = observe(n)
    ended = stamp()
    if package:
        require(release(wheel) == package, "changed wheel")
    require(bindings() == state and environment() == host, "worker changed")
    return dict(
        arm=arm,
        pid=os.getpid(),
        start=started,
        end=ended,
        host=host,
        package=package,
        kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        **result,
    )


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        data = measure(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]))
    print(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
