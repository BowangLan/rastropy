"""One CSV-to-CSV local search, with extra full-result checks outside the work clocks."""

import gc
import hashlib
import os
import platform
import resource
import sys
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_budget.worker import CPU, WALL, Audit, timings
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_update import study
from docs.benchmarks.keller_sample.worker import bindings
from examples import ztf_update


class LocalAudit(Audit):
    def check(self, name, fit, args, output, scope):
        super().check(name, fit, args, output, scope)
        model, t, _, p, _ = args
        result, k, _ = output
        ids = np.flatnonzero(result.power == result.power[k])
        masks = hashlib.sha256()
        for i in ids:
            mask = model.transit_mask(t, p[i], result.duration[i], result.transit_time[i])
            masks.update(mask)
        self.bands[name][fit].update(
            indices=ids.tolist(),
            masks=masks.hexdigest(),
            invalid=np.flatnonzero(np.isneginf(result.power)).tolist(),
        )


def worker(folder, arm, practice):
    require(arm in study.ARMS and __debug__ and "rastropy" not in sys.modules, "isolated process")
    data.conf.allow_internet = False
    machine = host()
    check = LocalAudit()
    rust = arm in study.RUST
    build = native = None
    if rust:
        from rastropy import _native

        lib = Path(_native.__file__).resolve()
        require(
            lib.is_relative_to((folder / "site").resolve()) and sha(lib) == study.previous.NATIVE,
            "public binary",
        )
        build = _native.build_info()
        native = sha(lib)
    versions = [platform.python_version(), astropy.__version__, np.__version__]
    modules = {
        m.__name__: sha(Path(m.__file__))
        for m in (core, _impl, methods, np._core._multiarray_umath)
    }
    stack = dict(versions=versions, modules=modules)
    require(digest(canonical(stack)) == study.previous.STACK, "reference")
    require(bindings() == check.original, "modified bindings")
    target = study.PRACTICE if practice else None
    out = folder / f"fits-{os.getpid()}.csv"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        gc.collect()
        a, b = CPU(), WALL()
        rows = ztf_update.run(*study.INPUT, out, rust=rust, target=target, audit=check)
        c, d = WALL(), CPU()
        kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(("rastropy" in sys.modules) == rust, "unexpected package")
    require(
        host() == machine and bindings() == check.original and check.prior is None, "restoration"
    )
    result = dict(rows=rows, file=sha(out), bands=check.bands)
    visit = dict(
        pid=os.getpid(),
        arm=arm,
        kib=kib,
        native=native,
        wall=timings(c - b, check.wall),
        cpu=timings(d - a, check.cpu),
        routes=check.routes,
        digest=digest(canonical(result)),
    )
    study.check_visit(visit, arm, result)
    return dict(host=machine, stack=stack, build=build, visit=visit, outcome=result)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    obj = worker(folder, sys.argv[2], sys.argv[3] == "practice")
    sys.stdout.buffer.write(canonical(obj) + b"\n")
