"""Offline checks of installed Astropy and downstream Specutils test modules."""

import json
import random
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
import specutils
from astropy.modeling.models import Chebyshev1D, Hermite1D, Legendre1D, Polynomial1D
from astropy.utils.data import conf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development312"))
from upstream import Outcome, digest, require  # noqa: E402


def run(mode, output):
    files = {}
    for pkg, names in (
        (astropy, ("modeling/tests/test_polynomial.py", "modeling/tests/test_fitters.py")),
        (specutils, ("tests/test_fitting.py", "tests/test_continuum.py")),
    ):
        for name in names:
            files[f"{pkg.__name__}/{name}"] = Path(pkg.__file__).parent / name

    def bindings():
        return tuple(
            vars(cls)[name]
            for cls in (Chebyshev1D, Polynomial1D, Legendre1D, Hermite1D)
            for name in ("fit_deriv", "horner" if cls is Polynomial1D else "clenshaw")
        )

    original = bindings()
    random.seed(3162026)
    np.random.seed(3162026)
    observer = Outcome()
    require("rastropy" not in sys.modules, "isolation")
    if mode == "current":
        import rastropy

    with (
        conf.set_temp("allow_internet", False),
        rastropy.accelerate_polynomial_fits(models=True)
        if mode == "current"
        else nullcontext() as scope,
    ):
        code = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                *(str(f) for f in files.values()),
            ],
            plugins=[observer],
        )
    require(original == bindings(), "restoration")
    require(("rastropy" in sys.modules) == (mode == "current"), "isolation")
    require(code == 0, "upstream failure")
    record = dict(
        files={n: digest(path.read_bytes()) for n, path in files.items()},
        versions={p.__name__: p.__version__ for p in (astropy, np, pytest, specutils)},
        counts={v: sum(r[2] == v for r in observer.cases) for v in ("passed", "skipped", "failed")},
        notices=len(observer.notices),
        outcomes=digest(json.dumps(observer.cases).encode()),
        warnings=digest(json.dumps(observer.notices).encode()),
    )
    if mode == "current":
        require(scope.restored, "scope exit")
        require(record == json.loads((output / "stock.json").read_bytes()), "different outcomes")
        record["counters"] = dict(
            evaluations=scope.evaluations,
            matrices=scope.matrices,
            bases=scope.bases,
            fallbacks=scope.fallbacks,
            restored=scope.restored,
        )
    output.mkdir(exist_ok=True, parents=True)
    (output / f"{mode}.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    arm = sys.argv[1]
    require(arm in ("stock", "current"), "role")
    run(arm, Path(sys.argv[2]))
