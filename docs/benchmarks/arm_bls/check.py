"""Check installed Rust and Astropy implementations before the full-grid timing."""

import argparse
import platform
import sys
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import _impl

import rastropy
from docs.benchmarks.arm_bls import study
from docs.benchmarks.astropy8_cost import worker
from docs.benchmarks.bls_screen import stress as likelihood
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.snr_screen import stress as snr
from rastropy import _native, _timeseries_checks


def check(practice=False):
    worker.pinned()
    label = study.previous.system()
    path = Path(_native.__file__).resolve()
    require(path.is_relative_to(Path(sys.prefix).resolve()), "installed extension")
    build = _native.build_info()
    require(
        build["profile"] == "release" and not build["fast_math"] and not build["debug_assertions"],
        "release flags",
    )
    issue = _timeseries_checks.arm_bls_issue(_native, _impl)
    require(issue is None, issue)
    if not practice:
        require(_timeseries_checks.ARM64 and label in ("arm", "apple"), "native ARM64")
        require(_native.arm_timeseries_fp_supported(), "rounding")
    count = 64 if practice else study.CASES
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        first = likelihood.stress(count)
        second = snr.stress(count)
    require(first == second, "defined trial counts")
    return dict(
        host=label,
        python=platform.python_version(),
        numpy=np.__version__,
        astropy=astropy.__version__,
        edition=rastropy.__version__,
        fused=_timeseries_checks.ARM64,
        native=sha(path),
        solver=sha(Path(_impl.__file__)),
        build=build,
        objectives=dict(likelihood=first, snr=second),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--practice", action="store_true")
    args = cli.parse_args()
    record = check(args.practice)
    with args.dest.open("xb") as f:
        f.write(study.previous.canonical(record))
    print(record, flush=True)
