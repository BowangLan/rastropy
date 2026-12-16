"""Run the dependency KDE examples with their own setup methods in new processes."""

import hashlib
import json
import os
import runpy
import subprocess
import sys
import warnings
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from study import KDE, require, sha

FILES = {
    "lenstronomy": (
        "test_Cosmo/test_kde_likelihood.py",
        "2b6a8c05bf9aadd187f0e3788de47a42afcef6f4e96cb15817301d4a23467a85",
        "TestKDELikelihood",
        "setup_method",
        "test_kde_likelihood",
    ),
    "hierarc": (
        "test_Likelihood/test_LensLikelihood/test_ddt_dd_kde_likelihood.py",
        "d45b96218d5c21492c6eb749f5652b4e474ae6ab9f6bd33061f14369a3ec1566",
        "TestDdtDdKDELikelihood",
        "setup",
        "test_log_likelihood",
    ),
}


def exercises(arm, dest):
    import lenstronomy
    import numpy as np
    from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

    original = KDELikelihood.logLikelihood
    results = {}
    for name, (relative, expected, cls, setup, example) in FILES.items():
        path = Path(lenstronomy.__file__).parents[1] / "test" / relative
        require(sha(path) == expected, "source")
        test = runpy.run_path(path)[cls]()
        error = None
        with ExitStack() as stack, warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            calls = {}
            if arm == "current":
                import rastropy as rt

                calls = stack.enter_context(rt.capture_dispatch())
                stack.enter_context(rt.accelerate_lensing_kde())
            getattr(test, setup)()
            try:
                getattr(test, example)()
            except Exception as exc:
                error = [type(exc).__name__, str(exc)]
            mode, bits, position, flag, extra = np.random.get_state()
        require(sha(path) == expected and KDELikelihood.logLikelihood is original, "restoration")
        results[name] = dict(
            error=error,
            rng=[mode, hashlib.sha256(bits.tobytes()).hexdigest(), position, flag, extra.hex()],
            warnings=[[w.category.__name__, str(w.message)] for w in seen],
            calls={":".join(k): v for k, v in calls.items()},
        )
    require(("rastropy" in sys.modules) == (arm == "current"), "isolation")
    Path(dest).write_text(json.dumps(results, sort_keys=True))


def compare():
    with TemporaryDirectory() as tmp:
        results = {}
        for arm in ("stock", "current"):
            path = Path(tmp) / arm
            subprocess.run(
                [sys.executable, "-B", __file__, arm, str(path)],
                check=True,
                env=dict(
                    os.environ,
                    OPENBLAS_NUM_THREADS="1",
                    OMP_NUM_THREADS="1",
                    MKL_NUM_THREADS="1",
                    PYTHONHASHSEED="0",
                ),
            )
            results[arm] = json.loads(path.read_bytes())
    for name in FILES:
        a, b = results["stock"][name], results["current"][name]
        require(not a["calls"] and b["calls"].get(KDE + ":rust:reuse", 0) > 0, "dispatch")
        require({**a, "calls": b["calls"]} == b, "outcome mismatch")
    stock = results["stock"]
    require(stock["lenstronomy"]["error"] is None, "lenstronomy test failed")
    failure = stock["hierarc"]["error"]
    require(
        failure and failure[0] == "NotImplementedError" and "interp2d" in failure[1],
        "expected the upstream interpolation failure",
    )
    return results["current"]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        exercises(*sys.argv[1:])
    else:
        print(json.dumps(compare(), sort_keys=True, indent=2))
