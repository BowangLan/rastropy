"""Record scalar and grid bytes independently of the measured host."""

import json
import os
import platform
import sys
from pathlib import Path

import numpy as np
import scaling

from docs.benchmarks.development275.schedule import host, require, sha

HERE = Path(__file__).resolve().parent


def run():
    import gammapy
    import scipy

    from rastropy import _gammapy_grid as grid
    from rastropy import _gammapy_sensitivity as scalar
    from rastropy import _native

    require(grid.available() and scalar._profile(), "libraries")
    require(_native.build_info()["profile"] == "release", "release")
    cases = {}
    for tier in scaling.SIZES:
        plan, x = scaling.inputs(tier)
        before = scaling.state(plan, x)
        expected = scaling.reference(plan, x)
        entries = grid.prepare(plan, x, float(x[0]), expected[0, 0])
        require(entries is not None and len(entries) == len(x), "admission")
        actual = np.array([entries[float(v)] for v in x])
        require(before == scaling.state(plan, x), "mutation")
        require(scaling.digest(expected) == scaling.digest(actual), "same-host mismatch")
        cases[tier] = dict(
            inputs=before,
            scalar=scaling.digest(expected),
            grid=scaling.digest(actual),
            data=expected.tobytes().hex(),
        )
        print(tier, cases[tier]["scalar"], flush=True)
    return dict(
        cases=cases,
        host=host(),
        run=os.environ.get("GITHUB_RUN_ID"),
        numpy=np.__version__,
        scipy=scipy.__version__,
        gammapy=gammapy.__version__,
        python=platform.python_version(),
        binary=sha(Path(_native.__file__)),
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES"),
        dispatch=np.lib.introspect.opt_func_info(func_name="^log$", signature="float64"),
        files={f: sha(HERE / f) for f in ("scaling.py", "replay.py")},
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open("x") as dest:
        print(json.dumps(run(), sort_keys=True, allow_nan=False), file=dest)
