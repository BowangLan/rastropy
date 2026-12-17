"""Run the pinned hierArc tests, calling their legacy setup() method explicitly."""

import argparse
import hashlib
import json
import random
import runpy
import sys
import warnings
from contextlib import ExitStack
from pathlib import Path

import hierarc
import numpy as np
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood

FILES = {
    "hierarchy_likelihood": (
        "TestLensLikelihood",
        "bd0a7187f22266103658135ba1552036132953880c60126365d80ac9bee0d7d8",
    ),
    "lens_sample_likelihood": (
        "TestLensLikelihood",
        "52429437fbdc89863ee077d80e9394b82be4a7623781eee6593cdab508cab3a5",
    ),
    "cosmo_likelihood": (
        "TestCosmoLikelihood",
        "0c77ce37dd1b68856b839a97c92c42aa4134d562ae5884b63ebfe0c233867465",
    ),
}
SITE = Path(hierarc.__file__).parents[1]


def clean(message):
    return str(message).replace(str(SITE), "<site>")


def rng():
    algo, data, i, flag, cached = np.random.get_state()
    return [algo, hashlib.sha256(data.tobytes()).hexdigest(), i, flag, cached.hex()]


def exercise(mode):
    if not __debug__ or "rastropy" in sys.modules:
        raise RuntimeError("start a fresh process with assertions")
    tests = {}
    for file, (name, expected) in FILES.items():
        path = SITE / "test/test_Likelihood" / f"test_{file}.py"
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(file)
        tests[file] = runpy.run_path(str(path))[name]
    observations = {}
    original = LensLikelihood.lens_log_likelihood
    with ExitStack() as stack:
        counts = {}
        if mode == "scoped":
            import rastropy as rt

            counts = stack.enter_context(rt.capture_dispatch())
            stack.enter_context(rt.accelerate_lens_predictions())
        for file, cls in tests.items():
            for name in sorted(k for k in vars(cls) if k.startswith("test_")):
                np.random.seed(295)
                random.seed(295)
                status = None
                with warnings.catch_warnings(record=True) as log:
                    warnings.simplefilter("always")
                    obj = cls()
                    try:
                        obj.setup()
                        getattr(obj, name)()
                    except Exception as err:
                        status = [type(err).__name__, clean(err)]
                observations[file + "." + name] = dict(
                    exception=status,
                    warnings=[[w.category.__name__, clean(w.message)] for w in log],
                    rng=rng(),
                )
    if LensLikelihood.lens_log_likelihood is not original:
        raise RuntimeError("leaked scope")
    return dict(observations=observations, dispatch={":".join(k): v for k, v in counts.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["stock", "scoped"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = exercise(args.mode)
    args.output.write_text(json.dumps(data, allow_nan=False, sort_keys=True, indent=1) + "\n")
    print(data["dispatch"])
    for name, row in data["observations"].items():
        if row["exception"]:
            print(name, row["exception"])
