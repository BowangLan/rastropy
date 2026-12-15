"""Single-process, end-to-end absorption_distance for SDSS DR7 redshifts."""

import argparse
import hashlib
import importlib.metadata
import json
import resource
import warnings
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import numpy as np
from schedule import ROOT, host, orders, require, sha

ARMS = ("stock", "repeat", "scope", "local")
SIZES = [1024, 16384, 105783]
ORDER = [list(ARMS), *orders(ARMS, 3)]
CATALOG = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"


def state(x):
    require(type(x) is np.ndarray and x.base is None and x.dtype == np.float64, "array")
    require(x.ndim == 1 and x.flags.writeable and np.isfinite(x).all(), "array properties")
    return dict(
        shape=list(x.shape),
        strides=list(x.strides),
        dtype=x.dtype.str,
        flags=x.flags.num,
        sha256=hashlib.sha256(x.tobytes()).hexdigest(),
    )


def run(z):
    from astropy.cosmology import FlatLambdaCDM

    import rastropy
    from rastropy.cosmology import FlatLambdaCDM as Local

    model = FlatLambdaCDM(70, 0.3)
    local = Local(70, 0.3)
    method = FlatLambdaCDM.absorption_distance
    before = state(z)
    rows = []
    reference = None
    for i, order in enumerate(ORDER):
        for arm in order:
            scoped = arm == "scope"
            target = local if arm == "local" else model
            with (
                warnings.catch_warnings(record=True) as log,
                rastropy.capture_dispatch() as dispatch,
            ):
                warnings.simplefilter("always")
                cpu = process_time_ns()
                start = perf_counter_ns()
                if scoped:
                    with rastropy.accelerate_absorption_distance() as scope:
                        answer = target.absorption_distance(z)
                else:
                    answer = target.absorption_distance(z)
                total = perf_counter_ns() - start
                cpu = process_time_ns() - cpu
            hits = dispatch["cosmology.FlatLambdaCDM.absorption_distance", "rust", ""]
            require(not log and hits == int(arm in {"scope", "local"}), "warnings or dispatch")
            if scoped:
                require(scope.hits == 1 and scope.restored and not scope.fallbacks, "scope state")
            require(FlatLambdaCDM.absorption_distance is method, "binding")
            current = state(answer)
            require(state(z) == before and answer.shape == z.shape, "input and shape")
            if reference is None:
                reference = current
            require(current == reference, "output mismatch")
            rows.append(
                dict(
                    round=i,
                    backend=arm,
                    total_ns=total,
                    cpu_ns=cpu,
                    hits=hits,
                    digest=current["sha256"],
                )
            )
            del answer
        print(len(z), i, "verified", flush=True)
    return dict(
        input=before,
        unique=len(np.unique(z)),
        minimum=z.min().item(),
        maximum=z.max().item(),
        output=reference,
        records=rows,
    )


def main():
    from benchmarks.prepare_sdss_dr7 import parse
    from rastropy import _native

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(_native.build_info()["profile"] == "release", "release required")
    z, integrity = parse(args.catalog, CATALOG)
    versions = {k: importlib.metadata.version(k) for k in ("astropy", "numpy", "scipy")}
    data = dict(
        host=host(),
        versions=versions,
        binary=sha(Path(_native.__file__)),
        integrity=integrity,
        lock=sha(ROOT / "uv.lock"),
        catalog=CATALOG,
        worker=sha(Path(__file__)),
        loader=sha(ROOT / "benchmarks/prepare_sdss_dr7.py"),
    )
    data["cases"] = [run(z[:n].astype(np.float64)) for n in SIZES]
    data["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with args.output.open("x") as f:
        print(json.dumps(data, allow_nan=False, sort_keys=True, indent=2), file=f)


if __name__ == "__main__":
    main()
