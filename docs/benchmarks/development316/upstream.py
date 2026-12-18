"""Offline checks of installed Astropy and downstream Specutils test modules."""

import json
import random
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
import specutils
from astropy.modeling.fitting import _NonLinearLSQFitter
from astropy.modeling.models import Chebyshev1D, Hermite1D, Legendre1D, Polynomial1D
from astropy.utils.data import conf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development312"))
from upstream import Outcome, digest, require  # noqa: E402


@contextmanager
def original_derivatives():
    """Count entries to Astropy's unmodified method on this Python 3.12 runner."""
    monitor = sys.monitoring
    code = _NonLinearLSQFitter._wrap_deriv.__code__
    tool = next(i for i in range(6) if monitor.get_tool(i) is None)
    counts = {"total": 0, "quadratic": 0}

    def entered(function, offset):
        counts["total"] += 1
        # In these pinned tests the only native nonlinear case is a weighted
        # quadratic on 10,000 points. Identify it from stock inputs alone.
        args = sys._getframe(1).f_locals
        if (
            type(args["model"]) is Polynomial1D
            and args["model"].degree == 2
            and args["x"].shape == (10_000,)
            and type(args["weights"]) is np.ndarray
        ):
            counts["quadratic"] += 1

    monitor.use_tool_id(tool, "specutils-derivative-count")
    try:
        monitor.register_callback(tool, monitor.events.PY_START, entered)
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield counts
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)


def check_replay(current, stock_count, original_count):
    # Optimizers can request a different number of derivatives on another CPU.
    # Each request here must either run in Rust or reach the original method.
    counters = current["counters"]
    require(original_count["quadratic"] == 0, "missed weighted quadratic")
    require(counters["matrices"] == stock_count["quadratic"] > 0, "native derivatives")
    require(counters["fallbacks"] == original_count["total"], "delegated derivatives")
    require(
        counters["matrices"] + counters["fallbacks"] == stock_count["total"], "total derivatives"
    )
    expected = json.loads(Path(__file__).with_name("upstream.json").read_bytes())
    expected["counters"]["fallbacks"] = original_count["total"]
    expected["counters"]["matrices"] = stock_count["quadratic"]
    require(current == expected, "changed upstream outcomes or native dispatch")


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
        original_derivatives() as entries,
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
    output.mkdir(exist_ok=True, parents=True)
    counts = output / "stock-derivatives.json"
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
        check_replay(record, json.loads(counts.read_bytes()), entries)
        print("Verified derivative calls", record["counters"])
    else:
        counts.write_text(json.dumps(entries) + "\n")
    (output / f"{mode}.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    arm = sys.argv[1]
    require(arm in ("stock", "current"), "role")
    run(arm, Path(sys.argv[2]))
