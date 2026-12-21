"""Recompute the archive in one isolated process per implementation. No timings."""

import argparse
import hashlib
import os
import sys
import warnings
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from astropy.utils import data

from docs.benchmarks.bls_dispatch import study
from docs.benchmarks.bls_wide import worker
from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.keller_sample.worker import bindings


def installed(mode, site):
    import rastropy as rt
    from rastropy import _native

    path = Path(_native.__file__).resolve()
    require(path.is_relative_to(site.resolve()), "installed Rust library")
    (wheel,) = (site.parent / "wheels").glob("*.whl")
    with ZipFile(wheel) as z:
        for name in z.namelist():
            if name.startswith("rastropy/"):
                require(z.read(name) == (site / name).read_bytes(), name)
    build = _native.build_info()
    counter = build.pop("bls_wide_trials", None)
    require(counter == (0 if mode == "counted" else None), "initial diagnostic state")
    return rt, dict(native=sha(path), wheel=sha(wheel), build=build)


def count(api):
    return api._native.build_info().get("bls_wide_trials")


def boundary(suite, size):
    """Fingerprint the actual calls to Astropy inside each differential test."""
    reference = suite.bls_impl
    state = hashlib.sha256()
    calls = 0

    def capture(*args):
        nonlocal calls
        calls += 1
        t, y, weight, period, width, pad, likelihood = args
        state.update(canonical([len(t), len(period), len(width), int(pad), bool(likelihood)]))
        for a in (t, y, weight, period, width):
            require(a.dtype == np.float64 and a.ndim == 1, "prepared grid")
            state.update(a.tobytes())
        result = reference(*args)
        valid = ~np.isneginf(result[0])
        require(np.array_equal(valid, np.isfinite(result[0])), "well-defined score")
        state.update(valid.tobytes())
        for column in result:
            require(column.dtype == np.float64 and column.shape == period.shape, "Astropy column")
            state.update(column[valid].tobytes())
        return result

    with patch.object(suite, "bls_impl", capture):
        counts = suite.stress(size)
    require(calls == size * counts.get("objectives", 1), "all reference calls")
    return dict(counts=counts, sha256=state.hexdigest())


def run(mode, site, output):
    require(__debug__ and "rastropy" not in sys.modules, "clean process")
    require("RASTROPY_DISABLE_ACCELERATION" not in os.environ, "enabled")
    data.conf.allow_internet = False
    machine = host()
    hardware = study.pilot.hardware()
    before = bindings()
    expected = study.reference()
    expected_stack = digest(canonical(worker.reference()))
    require(expected_stack == study.pilot.scores.STACK, "local Astropy and NumPy")
    api, binary = None, dict(native=None, wheel=None, build=None)
    if mode != "stock":
        api, binary = installed(mode, site)
    inputs = list(study.pilot.inputs(False))
    records, counts = {}, {}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for key in study.pilot.SETTINGS:
            records[key], counts[key] = [], []
            for args in inputs:
                start = count(api) if api else None
                value = worker.search(args, key, api, None)
                end = count(api) if api else None
                if mode == "counted":
                    counts[key].append(end - start)
                else:
                    require(start is end is None, "no counter")
                records[key].append(value)
            require(canonical(records[key]) == canonical(expected[key]), "answers for " + key)
        controls = None
        if api:
            from scripts.check_preview_routes import GRIDS, likelihood, snr, weighted

            controls = {
                k: boundary(suite, GRIDS)
                for k, suite in [("likelihood", likelihood), ("snr", snr), ("weighted", weighted)]
            }
            after = api._native.build_info()
            after.pop("bls_wide_trials", None)
            require(after == binary["build"], "same native options")
            require(sha(Path(api._native.__file__)) == binary["native"], "unchanged library")
    require(before == bindings() and host() == machine, "restored environment")
    require((mode == "stock") == ("rastropy" not in sys.modules), "independent Astropy")
    result = dict(
        **binary,
        mode=mode,
        stack=expected_stack,
        answers=digest(canonical(records)),
        wide=counts if mode == "counted" else None,
        coverage={k: len(v) for k, v in records.items()},
        controls=controls,
    )
    study.check(result, mode, hardware["eligible"], expected)
    with output.open("xb") as f:
        f.write(canonical(result) + b"\n")
    print(mode, "matches", sha(output))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=study.MODES)
    cli.add_argument("site", type=Path)
    cli.add_argument("output", type=Path)
    run(**vars(cli.parse_args()))
