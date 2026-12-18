"""Batch ON/OFF observations inside a synchronous, single-parameter search."""

from contextlib import contextmanager
from functools import wraps
from types import FunctionType, MethodType

import numpy as np
from gammapy.datasets import Datasets
from gammapy.modeling import Parameter, Parameters
from gammapy.modeling import iminuit as backend

from . import _gammapy_fits as fits
from . import _gammapy_models as models
from . import _native
from ._config import record_dispatch

_SETUP = backend.setup_iminuit
_OPTIMIZE = backend.optimize_iminuit
_LIKELIHOOD = backend.MinuitLikelihood
_FCN = _LIKELIHOOD.fcn
_MIGRAD = backend.Minuit.migrad
_SUM = Datasets.stat_sum
_TOTAL = getattr(_native, "wstat_total", None)
_OP = "gammapy.Datasets.stat_sum"
_LIVE = (
    (Parameters, "prior_stat_sum", Parameters.prior_stat_sum),
    (Parameter, "prior", Parameter.prior),
    (Parameter, "value", Parameter.value),
    (np, "log", np.log),
    *models._BINDINGS,
)
_DECLINE = (AttributeError, IndexError, KeyError, TypeError, ValueError, ArithmeticError)


def _eligible(ds, p):
    if (
        _TOTAL is None
        or type(_SUM) is not FunctionType
        or _SUM.__code__.co_qualname != "Datasets.stat_sum"
        or _SUM.__globals__ is not vars(models.datasets_core)
        or Datasets.stat_sum is not _SUM
        or type(p) is not Parameter
        or p.prior is not None
        or type(p._scan_values) not in (type(None), np.ndarray)
        or "stat_sum" in vars(ds)
        or len(ds) < 2
        or not all(getattr(obj, name, None) is val for obj, name, val in _LIVE)
        or (Datasets.models is not models._MODELS and Datasets.models is not models._INSTALLED)
    ):
        return False
    sky = ds[0]._models[0]
    if (
        sky.spectral_model.norm is not p
        or sky.spatial_model is not None
        or sky.temporal_model is not None
        or len({id(d) for d in ds}) != len(ds)
        or any(
            d._models[0] is not sky
            or d._models._penalties is not None
            or "stat_sum_likelihood" in vars(d)
            for d in ds
        )
    ):
        return False
    # The no-covariance getter only builds a transient model list.
    # Otherwise require the guarded single-parameter propagation path.
    return ds._covariance is None or (
        models._INSTALLED is not None and Datasets.models is models._INSTALLED
    )


def _syncable(ds, sky, p):
    if ds._covariance is None:
        return True
    parent = models._scalar(ds._covariance, p, parent=True)
    first = models._scalar(sky._covariance, p)
    second = models._scalar(sky.spectral_model._covariance, p)
    return (
        parent is not None
        and first is not None
        and second is not None
        and len({id(parent), id(first), id(second)}) == 3
        and parent[0, 0] >= 0.0
        and type(p.error) is float
        and abs(p.error) <= 1e100
        and "_set_quantity_str_float" not in vars(p)
    )


class _Batch:
    def __init__(self, rows):
        self.rows = rows
        self.anchor = rows[0].anchor
        self.columns = np.concatenate([t.columns for t in rows], axis=1)
        self.fixed = np.stack(
            [np.concatenate([getattr(t, field) for t in rows]) for field in ("on", "off", "gof")]
        )
        self.mask = np.stack([t.mask for t in rows]).view(np.uint8)

    def evaluate(self, ratio):
        work = fits._KERNEL(self.columns, ratio)
        if work is None:
            return None
        np.log(work[2:], out=work[2:])
        value = _TOTAL(self.fixed, work[1:], self.mask)
        if value is None:
            return None
        return np.float64(value), work[0].reshape(self.mask.shape)

    def run(self, ds, p):
        value = p.value
        if (
            type(value) is not float
            or not 1e-30 <= abs(value) <= 1e30
            or value == self.anchor
            or not all(t.live() for t in self.rows)
        ):
            return None
        ratio = value / self.anchor
        result = self.evaluate(ratio)
        if result is None:
            return None
        total, predictions = result
        if ds._covariance is not None:
            # Each getter synchronizes incoming submatrices, then replaces
            # them. Only the first incoming and last outgoing arrays escape.
            # Repeating this with identical parent variance is idempotent.
            _ = ds.models
        for row, data in zip(self.rows, predictions, strict=True):
            row.publish(value, ratio, data)
            record_dispatch(fits._OP, "rust", "profile")
        return total


def _prepare(ds, p, plans, reference):
    rows = [plans[id(d)] for d in ds]
    if (
        type(reference) is not np.float64
        or any(type(t) is not fits._Trial or t.p is not p for t in rows)
        or len({id(t.ev) for t in rows}) != len(rows)
        or not _syncable(ds, ds[0]._models[0], p)
    ):
        return None
    width = rows[0].mask.size
    if (
        width > 8192
        or len(rows) * width > 1 << 20
        or not all(t.mask.size == width and t.anchor == rows[0].anchor for t in rows)
    ):
        return None
    batch = _Batch(rows)
    checked = batch.evaluate(p.value / batch.anchor)
    if checked is None or checked[0].tobytes() != reference.tobytes():
        return None
    return batch


def _standard_minuit():
    return (
        backend.setup_iminuit is _SETUP
        and type(_SETUP) is FunctionType
        and _SETUP.__code__.co_qualname == "setup_iminuit"
        and _SETUP.__globals__ is vars(backend)
        and backend.optimize_iminuit is fits.fit.optimize_iminuit is _OPTIMIZE
        and type(_OPTIMIZE) is FunctionType
        and _OPTIMIZE.__code__.co_qualname == "optimize_iminuit"
        and _OPTIMIZE.__globals__ is vars(backend)
        and backend.MinuitLikelihood is _LIKELIHOOD
        and _LIKELIHOOD.fcn is _FCN
        and backend.Minuit.migrad is _MIGRAD
    )


@contextmanager
def _optimizer(active, ds, evaluate):
    # Fit keeps its Minuit object, which holds a bound MinuitLikelihood.fcn.
    # Leave both that method and Datasets.stat_sum intact. Only borrow the
    # likelihood's function for the duration of the synchronous fit.
    borrowed = None

    @wraps(_SETUP)
    def setup(*args, **kwargs):
        nonlocal borrowed
        result = _SETUP(*args, **kwargs)
        likelihood = result[1]
        if (
            borrowed is None
            and type(likelihood) is _LIKELIHOOD
            and likelihood.store_trace is False
            and type(likelihood.function) is MethodType
            and likelihood.function.__self__ is ds
            and likelihood.function.__func__ is _SUM
            and active()
        ):
            replacement = MethodType(evaluate, ds)
            borrowed = likelihood, likelihood.function, replacement
            likelihood.function = replacement
        return result

    try:
        backend.setup_iminuit = setup
        yield
    finally:
        if backend.setup_iminuit is setup:
            backend.setup_iminuit = _SETUP
        if borrowed is not None:
            likelihood, original, replacement = borrowed
            if likelihood.function is replacement:
                likelihood.function = original


@contextmanager
def trials(active, plans, args, kwargs, *, optimize=False):
    ds = args[1] if len(args) > 1 else kwargs.get("datasets")
    p = args[2] if len(args) > 2 else kwargs.get("parameter")
    try:
        if optimize:
            p = ds[0]._models[0].spectral_model.norm
        ready = _eligible(ds, p) and (not optimize or _standard_minuit())
    except _DECLINE:
        ready = False
    if not ready:
        yield
        return

    getter = Datasets.models
    batch = None
    prepare = True

    @wraps(_SUM)
    def evaluate(*a, **kw):
        nonlocal prepare, batch
        if (
            len(a) != 1
            or a[0] is not ds
            or kw
            or fits._TRIALS.get() is not plans
            or Datasets.stat_sum is not (_SUM if optimize else evaluate)
            or Datasets.models is not getter
            or getattr(_native, "wstat_total", None) is not _TOTAL
            or not active()
        ):
            return _SUM(*a, **kw)
        if batch is not None:
            value = batch.run(ds, p)
            if value is not None:
                record_dispatch(_OP, "rust", "minuit norm" if optimize else "shared norm")
                return value
            # At the anchor every row takes the reference path and
            # refreshes its individual plan. Recheck the entire group
            # against that new reference before resuming the search.
            prepare = p.value == batch.anchor
            batch = None
        value = _SUM(*a, **kw)
        if prepare:
            prepare = False
            try:
                batch = _prepare(ds, p, plans, value)
            except _DECLINE:
                batch = None
        return value

    try:
        if optimize:
            with _optimizer(active, ds, evaluate):
                yield
        else:
            Datasets.stat_sum = evaluate
            yield
    finally:
        batch = None
        if not optimize and Datasets.stat_sum is evaluate:
            Datasets.stat_sum = _SUM
