"""One worker, one implementation, one pass through each selected task."""

import json
import os
import resource
import sys
from importlib.metadata import version
from pathlib import Path

from work import CASES, digest, exercise, inputs

from docs.benchmarks.development275.schedule import require, sha


def worker(directory, tier, arm, gate):
    from scipy import optimize

    require(optimize.least_squares is not None and "rastropy" not in sys.modules, "clean launch")
    enabled = arm == "current"
    binary = None
    if enabled:
        from rastropy import _gaussian, _gaussian_line, _native

        binary = sha(Path(_native.__file__))
        require(_native.build_info()["profile"] == "release", "debug build")
        for mod in (_gaussian, _gaussian_line, _native):
            require(directory / "install" in Path(mod.__file__).resolve().parents, "wrong install")
        require(len(_gaussian_line._ORIGINAL) == 2, "unsupported methods")

    data = inputs(directory / "solar.npy", tier)
    result = {case: exercise(case, data, tier, enabled, gate) for case in CASES}
    require(("rastropy" in sys.modules) == enabled, "reference isolation")
    return dict(
        arm=arm,
        gate=gate,
        binary=binary,
        input=digest(*data),
        cpus=sorted(os.sched_getaffinity(0)),
        packages={name: version(name) for name in ("astropy", "numpy", "scipy")},
        tasks=result,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    out, tier, arm, gate = sys.argv[1:]
    print(json.dumps(worker(Path(out), tier, arm, gate == "1"), allow_nan=False))
