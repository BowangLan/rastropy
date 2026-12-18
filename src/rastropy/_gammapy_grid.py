"""Evaluate an ON/OFF scan in bulk, retaining each original scalar trial."""

import hashlib
from functools import wraps
from pathlib import Path
from types import MethodType

import gammapy
import numpy as np
from gammapy.stats import utils
from gammapy.utils import interpolation
from scipy import special

from . import _gammapy_sensitivity as sensitivity
from . import _native

_GRID = getattr(_native, "asimov_grid", None)
_SIGMA = utils.ts_to_sigma_sensitivity
_SCALE = interpolation.interpolation_scale
_FILES = {
    "stats/utils": "0e642ac49719e136f3d63b3587b609a82b2f6312fff0456c805f5500c76ec7fe",
    "utils/interpolation": "a8959b198651e2fa569b9eb5b839949cfbb3846e7dabe38766ae6c554874acb8",
}
_DECLINE = (ArithmeticError, AttributeError, TypeError, ValueError, IndexError, RuntimeError)


def available():
    if _GRID is None or not _standard():
        return False
    base = Path(gammapy.__file__).parent
    try:
        return all(
            hashlib.sha256((base / (path + ".py")).read_bytes()).hexdigest() == want
            for path, want in _FILES.items()
        )
    except OSError:
        return False


def _standard():
    return (
        getattr(_native, "asimov_grid", None) is _GRID
        and sensitivity.parameter.ts_to_sigma_sensitivity is _SIGMA
        and utils.ts_to_sigma_sensitivity is _SIGMA
        and sensitivity.roots.interpolation_scale is _SCALE
        and all(v == ("raise" if k == "memory" else "ignore") for k, v in special.geterr().items())
    )


def statistics(plan, values):
    template, background, anchors, inputs, zero = plan
    blocks = _GRID(template, background, anchors, values)
    if blocks is None:
        return None
    n = len(values)
    planes = blocks.reshape(n, 2, len(inputs), *zero.shape)
    off, alpha, masks = zip(*inputs, strict=True)
    # Convert separately, as in wstat, before mixing integer or endian dtypes.
    off = np.stack(off, dtype=np.float64)
    alpha = np.stack(alpha)
    totals = []
    for signal in (planes[:, 0], zero):
        terms = sensitivity.stats.wstat(planes[:, 1], off, alpha, signal)
        np.nan_to_num(terms, copy=False)
        total = np.zeros(n)
        for i, mask in enumerate(masks):
            # Boolean indexing can put the trial dimension last in memory.
            # A strided reduction need not use NumPy's pairwise sum.
            selected = np.ascontiguousarray(terms[:, i][:, mask])
            total += np.sum(selected, axis=1)
        totals.append(total + 0.0)
    return totals[1] - totals[0]


def prepare(plan, values, value, expected):
    """Decline the complete proposal if its first reference point disagrees."""
    try:
        if not _standard() or value != values[0]:
            return None
        ts = statistics(plan, values)
        if ts is None or ts[0].tobytes() != expected.tobytes():
            return None
        # Leave exceptional and out-of-range tail conversions to the scalar
        # callback. In particular a negative TS can occur by cancellation.
        ok = (ts >= 0) & (ts <= 1e8)
        if not ok[0]:
            return None
        sigmas = _SIGMA(ts[ok])
        if sigmas[0].tobytes() != _SIGMA(expected).tobytes():
            return None
        # A log grid can start so close to zero that both hypotheses
        # agree. Cross-check a second point near a 5-sigma search as well.
        j = int(np.argmin(np.abs(ts[ok] - 25.0)))
        scalar = sensitivity._statistic(plan, float(values[ok][j]))
        if (
            scalar is None
            or scalar.tobytes() != ts[ok][j].tobytes()
            or _SIGMA(scalar).tobytes() != sigmas[j].tobytes()
        ):
            return None
        return {float(v): (t, s) for v, t, s in zip(values[ok], ts[ok], sigmas, strict=True)}
    except _DECLINE:
        return None


def scan(work, search, estimator, datasets):
    """Use the actual search bounds without copying a Parameter a second time."""
    original = sensitivity._FIND

    @wraps(original)
    def find(*args, **kwargs):
        if (
            sensitivity._CURRENT.get() is not work
            or len(args) != 3
            or type(args[0]) is not MethodType
            or args[0].__self__ is not estimator
            or args[0].__func__ is not sensitivity.Estimator._fcn
            or kwargs.get("nbin") != 100
            or type(kwargs.get("points_scale")) is not str
            or kwargs["points_scale"] not in ("lin", "linear", "log", "sqrt")
            or any(type(v) not in (float, np.float64, int) for v in args[1:])
            or not _standard()
            or not sensitivity._standard()
        ):
            return original(*args, **kwargs)
        f, lower, upper = args
        try:
            scale = _SCALE(kwargs["points_scale"])
            x = scale.inverse(np.linspace(scale(lower), scale(upper), 101))
            positive = ()
            if (
                x.dtype == np.float64
                and np.all(np.isfinite(x))
                and np.all(x[1:] > x[:-1])
                and x[0] >= 0
            ):
                positive = x[x > 0]
        except _DECLINE:
            positive = ()
        if len(positive) < 8:
            return original(*args, **kwargs)
        work.proposal = positive

        @wraps(f)
        def objective(value, ds):
            if (
                ds is not datasets
                or work.batch is None
                or not _standard()
                or not sensitivity._standard()
                or sensitivity._CURRENT.get() is not work
            ):
                return f(value, ds)
            # Preserve the setter's input type, the null restoration, dispatch
            # order and solver endpoint evaluations. Never round a lookup key.
            estimator.parameter.value = value
            result = estimator.test.ts_asimov(ds)
            entry = work.batch.get(float(value)) if work.batch is not None else None
            sigma = entry[1] if entry is not None and entry[0] is result else _SIGMA(result)
            return sigma - estimator.n_sigma

        return original(objective, lower, upper, **kwargs)

    token = sensitivity._LOCAL_FIND.set(find)
    try:
        sensitivity.parameter.find_roots = find
        return search(estimator, datasets)
    finally:
        sensitivity._LOCAL_FIND.reset(token)
        if sensitivity.parameter.find_roots is find:
            sensitivity.parameter.find_roots = original
