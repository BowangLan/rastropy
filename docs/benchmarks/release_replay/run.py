"""Replay the 97 original ZTF searches with an installed release. No speed measurements."""

import argparse
import platform
import sys
import warnings
from pathlib import Path
from zipfile import ZipFile

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl, core, methods
from astropy.utils import data

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_budget.worker import Audit
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.keller_sample import study, worker
from examples import ztf_eclipses


def identity(wheel):
    import rastropy
    from rastropy import _native

    native = Path(_native.__file__).resolve()
    require(native.is_relative_to(Path(sys.prefix).resolve()), "outside virtual environment")
    require(native.parent == Path(rastropy.__file__).resolve().parent, "mixed install")
    with ZipFile(wheel) as z:
        require(z.read("rastropy/" + native.name) == native.read_bytes(), "different native code")
        for name in z.namelist():
            if name.startswith("rastropy/") and name.endswith(".py"):
                require(z.read(name) == (native.parents[1] / name).read_bytes(), name)
    build = _native.build_info()
    require(
        build["profile"] == "release" and not build["fast_math"] and not build["debug_assertions"],
        "expected release profile",
    )
    return dict(
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        platform=platform.platform(),
        modules={
            m.__name__: sha(Path(m.__file__))
            for m in (core, _impl, methods, np._core._multiarray_umath)
        },
        wheel=wheel.name,
        sha256=sha(wheel),
        native=sha(native),
        build=build,
        inputs={"keller": sha(study.HERE / "epochs.csv"), "gaia": sha(signals.EPOCHS)},
        script=sha(Path(__file__)),
    )


def binary(name, api):
    t, flux, error = worker.app.read(study.HERE / "epochs.csv", name)
    gates = worker.app.cuts(flux, error)
    bands = {}
    routes = {}
    initial = worker.bindings()
    for key in worker.app.BANDS:
        bands[key], checks = worker.run_band(name, t, flux, key, api)
        routes[key] = checks["route"]
        require(worker.bindings() == initial, "modified Astropy bindings")
    science = dict(
        name=name, smoke=False, initial=gates, bands=bands, decision=worker.score(name, bands)
    )
    return dict(
        sample="keller",
        name=name,
        periods=sum(b["sizes"][1] for b in bands.values()),
        routes=routes,
        science=digest(canonical(science)),
    )


def candidate(name, epochs, api):
    check = Audit()
    row = ztf_eclipses.search(name, epochs, screen=False, plan=False, api=api, audit=check)
    return dict(
        sample="gaia",
        name=name,
        periods=row["periods"],
        routes=check.routes[name],
        science=digest(canonical(check.bands[name])),
        row=digest(canonical(row)),
    )


def replay(wheel, output):
    require(__debug__ and "rastropy" not in sys.modules, "clean interpreter required")
    data.conf.allow_internet = False
    with warnings.catch_warnings(), output.open("xb") as f:
        warnings.simplefilter("error")
        meta = identity(wheel)
        import rastropy

        def write(entry):
            f.write(canonical(entry) + b"\n")
            f.flush()

        write(meta)
        for i, name in enumerate(study.TARGETS):
            write(binary(name, rastropy))
            print("Keller", i, name, flush=True)
        curves = signals.load()
        for i, name in enumerate(signals.sources()):
            write(candidate(name, curves[name], rastropy))
            print("Gaia", i, name, flush=True)
        require(identity(wheel) == meta, "modified installation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, help="original installed .whl")
    parser.add_argument("output", type=Path, help="new file for this run")
    replay(**vars(parser.parse_args()))
