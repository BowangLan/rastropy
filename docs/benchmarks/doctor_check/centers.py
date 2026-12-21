"""Regenerate the x86-64 arrays used to audit weighted BLS across platforms."""

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl
from astropy.utils import data

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.keller_sample.worker import bindings
from docs.benchmarks.weighted_bls import study, worker

FIELDS = ("period", "duration", "transit_time")


def band(folder, api, series, key):
    t, x, dy = series[:3]
    p, widths, df = grid(key, np.ptp(t))
    model = BoxLeastSquares(t, x, dy=dy)
    args = (model, t, x, p, widths)
    before = snapshot(*args)
    with api.accelerate_transit_search(workers=1) as scope:
        result = worker.peak(model, t, p, widths, "snr")
    route = [scope.accepted, scope.declined, scope.last_workers, scope.restored]
    require(route == [1, 0, 1, True], "one Rust dispatch")
    checked, empty = worker.bridge.defined(result, (*args[1:], dy))
    require(not empty and model.dy.tobytes() == dy.tobytes(), "defined trial and errors")
    record = worker.record((*args, df), checked, before)
    record.update(candidate=worker.candidate(result), no_fit=empty)
    study.check_band(key, record, series, "snr")
    for field in SCIENCE:
        value = result[0][field]
        require(digest(value) == record["sha256"][field], field)
        np.save(folder / f"{key}-{field}.npy", value, allow_pickle=False)
    return record


def generate(folder):
    data.conf.allow_internet = False
    require(sys.version_info[:2] == (3, 12), "CPython 3.12")
    wheel, record = c.read(7)["x86312"]
    anchor = bindings()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        import rastropy as rt
        from rastropy import _native

        require(
            sha(Path(_native.__file__)) == wheel["native"], "install the Linux x86-64 full preview"
        )
        require(sha(Path(_impl.__file__)) == record["reference_sha256"], "Astropy reference")
        folder.mkdir(exist_ok=False)
        series, meta = study.prepare(0, False)
        bands = {}
        for key in BANDS:
            bands[key] = band(folder, rt, series, key)
            require(digest(np.stack(series[:3])) == meta["fingerprint"], "unchanged photometry")
            require(anchor == bindings(), "binding restoration")
            print(key, bands[key]["sizes"], bands[key]["sha256"]["transit_time"], flush=True)
        result = dict(inputs=meta, bands=bands, decision=study.base.decision(bands, meta))
        study.check_science(result, series, meta, "snr")
        raw = canonical(
            dict(native=wheel["native"], reference=record["reference_sha256"], science=result)
        )
        (folder / "x86.json").write_bytes(raw + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    generate(parser.parse_args().folder)
