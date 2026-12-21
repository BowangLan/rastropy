"""Check a weighted depth-SNR search on both complete J1637+4917 period grids."""

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.timeseries.periodograms.bls import _impl
from astropy.utils import data

from benchmarks.keller_bls import BANDS
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.keller_sample.worker import bindings
from docs.benchmarks.weighted_bls import study, worker


def observe(rust, practice=False):
    require(__debug__ and "rastropy" not in sys.modules, "fresh interpreter")
    data.conf.allow_internet = False
    before = bindings()
    api = native = None
    if rust:
        import rastropy as api
        from rastropy import _native

        path = Path(_native.__file__).resolve()
        require(path.is_relative_to(Path(sys.prefix).resolve()), "installed library")
        native = sha(path)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        series = study.read(0, practice)
        meta = study.metadata(0, practice, series)
        require(meta["name"] == "J1637+4917" and len(series.time) == 897, "sample")
        bands, routes = {}, {}
        for key in BANDS:
            # Discard clocks. This is a behavioral check with no relative timing claim.
            bands[key], measurements = worker.search(series, key, "snr", api)
            routes[key] = measurements["route"]
            require(bindings() == before, "restored bindings")
            require(digest(np.stack(series[:3])) == meta["fingerprint"], "unchanged photometry")
        answer = dict(inputs=meta, bands=bands, decision=study.base.decision(bands, meta))
        study.check_science(answer, series, meta, "snr")
    require(not notes, [str(n.message) for n in notes])
    require(rust == ("rastropy" in sys.modules), "stock import isolation")
    return dict(science=answer, routes=routes, binary=sha(Path(_impl.__file__)), native=native)


def compare(stock, fast, reference, native, practice=False):
    require(stock["binary"] == fast["binary"] == reference, "same Astropy BLS binary")
    require(stock["native"] is None and fast["native"] == native, "Rastropy installation")
    require(stock["routes"] == dict.fromkeys(BANDS), "stock isolation")
    require(fast["routes"] == {k: [1, 0, 1, True] for k in BANDS}, "scoped grids")
    require(canonical(stock["science"]) == canonical(fast["science"]), "equal observations")
    science = stock["science"]
    series, meta = study.prepare(0, practice)
    # Astropy and Rastropy on one host must agree exactly, including the
    # screening summaries. Different machines may round the moments differently.
    for key in ("variance_ratio", "skew"):
        supplied = science["inputs"]["info"]["pre"][key]
        local = meta["info"]["pre"][key]
        require(abs(supplied - local) < 1e-12, "cross-platform moment")
        meta["info"]["pre"][key] = supplied
    study.check_science(science, series, meta, "snr")
    require(all(not b["no_fit"] for b in science["bands"].values()), "defined trials")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("stock", "rust"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--practice", action="store_true")
    args = parser.parse_args()
    record = observe(args.arm == "rust", args.practice)
    with args.output.open("xb") as stream:
        stream.write(canonical(record) + b"\n")
    print(args.arm, sha(args.output))
