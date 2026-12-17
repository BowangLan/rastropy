"""Execute one stock, control or scoped visit, observing products off the clock."""

import gc
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.io import fits
from spectral_cube import SpectralCube, _moments
from study import (
    GUIDES,
    METHODS,
    ROOT,
    RUNTIME,
    SHAPES,
    arms,
    digest,
    encode,
    read,
    replay,
    require,
    sha,
)


def bindings():
    return (_moments.moment_cubewise, _moments.moment_slicewise, _moments.moment_raywise)


def snapshot(projection):
    return dict(
        values=replay.array(projection, np),
        flags=projection.flags.num,
        header=replay.sha(projection.header.tostring().encode()),
        wcs=replay.sha(projection.wcs.to_header().tostring().encode()),
        meta=repr(projection.meta),
        mask=replay.array(projection.mask.include(), np),
    )


def maps(folder, task, method, package, gate):
    gc.collect()
    before = bindings()
    with (
        warnings.catch_warnings(record=True) as seen,
        package.capture_dispatch() if package and gate else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with package.accelerate_spectral_cube() if package else nullcontext():
            with fits.open(folder / "hi4pi.fits") as hdus:
                cube = SpectralCube.read(hdus)
            if task == "medium":
                cube = cube.subcube(
                    xlo=306 * u.deg, xhi=295 * u.deg, ylo=-46 * u.deg, yhi=-40 * u.deg
                )
            if task != "super":
                cube = cube.spectral_slab(-300 * u.km / u.s, 300 * u.km / u.s)
            cube = cube.with_spectral_unit(u.km / u.s)
            begin = time.perf_counter_ns()
            integrated = cube.moment0(how=method)
            centroid = cube.moment1(how=method)
            width = cube.linewidth_sigma(how=method)
            done = time.perf_counter_ns()
        elapsed = time.perf_counter_ns() - start
        cpu = time.process_time_ns() - cpu
        require(bindings() == before, "restoration")
        require(list(cube.shape) == SHAPES[task] and hdus._file.closed, "cube and file")
        observed = dict(
            input=replay.array(cube._data, np),
            closed=hdus._file.closed,
            products=[snapshot(x) for x in (integrated, centroid, width)],
            warnings=[
                [w.category.__name__, str(w.message), Path(w.filename).name, w.lineno] for w in seen
            ],
            cached=[(f.__name__, args) for f, args in cube._cache],
            validated=cube._wcs in cube._mask._wcs_whitelist,
        )
        counts = [[*k, n] for k, n in sorted(calls.items())]
        return dict(
            observed=observed,
            dispatch=counts,
            ns=dict(total=elapsed, cpu=cpu, reductions=done - begin),
            restored=True,
        )


def tutorial(folder, task, arm, package, gate):
    notebook = read(folder / "cube-original.ipynb")
    cells = {
        i: compile("".join(cell["source"]), f"<cell {i}>", "exec")
        for i, cell in enumerate(notebook["cells"])
        if cell["cell_type"] == "code"
    }
    ns = {"hi_datafile": str(folder / "hi4pi.fits")}
    exec(cells.pop(1), ns)
    del cells[3]
    before = bindings()
    old = replay.SCOPES
    if arm == "current":
        replay.SCOPES = (*old, "spectral_cube")

    # Suppress instrumentation on scored visits without editing the archived observer.
    class NoAudit:
        @staticmethod
        def capture_dispatch():
            return nullcontext({})

        def __getattr__(self, name):
            return getattr(package, name)

    try:
        gc.collect()
        row = replay.once(
            folder, cells, ns.copy(), task == "hhli", NoAudit() if package and not gate else package
        )
    finally:
        replay.SCOPES = old
    require(bindings() == before, "restoration")
    return dict(**row, restored=True)


def run(folder, task, arm, index):
    require(__debug__ and arm in arms(task) and "rastropy" not in sys.modules, "clean interpreter")
    versions = [
        platform.python_version(),
        *(version(k) for k in ("astropy", "numpy", "spectral-cube", "reproject", "matplotlib")),
    ]
    require(versions == RUNTIME, "runtime " + str(versions))
    package = binary = None
    if arm in ("current", "previous"):
        sys.path.insert(0, str(folder / "site"))
        import rastropy as package
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "native build")
        binary = sha(Path(_native.__file__))
        for file in ("_cube_moments.py", "__init__.py", "_config.py"):
            require(
                sha(Path(package.__file__).with_name(file)) == sha(ROOT / "src/rastropy" / file),
                file,
            )
    if task in GUIDES:
        rows = {"guide": tutorial(folder, task, arm, package, index == 0)}
    else:
        rows = {m: maps(folder, task, m, package, index == 0) for m in METHODS}
    require(package or "rastropy" not in sys.modules, "unexpected import")
    for row in rows.values():
        row["digest"] = digest(row["observed"])
    return dict(
        arm=arm,
        binary=binary,
        versions=versions,
        gate=index == 0,
        rows=rows,
        cpus=sorted(os.sched_getaffinity(0)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    folder, task, arm, index, dest = sys.argv[1:]
    with Path(dest).open("xb") as f:
        f.write(encode(run(Path(folder), task, arm, int(index))))
