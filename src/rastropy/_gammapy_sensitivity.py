"""Reuse validated ON/OFF arrays for one synchronous normalization search."""

import hashlib
import math
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import FunctionType

import astropy
import gammapy
import numpy as np
import scipy
from astropy import units as u
from gammapy.datasets import Datasets, SpectrumDatasetOnOff
from gammapy.datasets import map as maps
from gammapy.datasets.evaluator import MapEvaluator
from gammapy.estimators import parameter
from gammapy.estimators.parameter import ParameterSensitivityEstimator as Estimator
from gammapy.maps import RegionGeom, RegionNDMap
from gammapy.modeling import Parameter
from gammapy.modeling.models import ScaleSpectralModel, SkyModel
from gammapy.modeling.models.core import DatasetModels
from gammapy.modeling.selection.nested import NestedModelSelection as Selection
from gammapy.stats import fit_statistics as stats
from gammapy.utils import roots

from . import _native
from ._config import acceleration_enabled, record_dispatch

_FIND = roots.find_roots
_LOCAL_FIND = ContextVar("asimov_find_roots", default=_FIND)
_SEARCH = Estimator.parameter_matching_significance
_TS = Selection.ts_asimov
_PREDICT = getattr(_native, "asimov_counts", None)
_ACTIVE = ContextVar("asimov_scope", default=None)
_CURRENT = ContextVar("asimov_search", default=None)
_OP = "gammapy.ParameterSensitivityEstimator.ts_asimov"
_FILES = """
datasets/core datasets/evaluator datasets/map datasets/spectrum estimators/parameter
modeling/selection/nested modeling/parameter modeling/covariance modeling/models/core
modeling/models/cube modeling/models/spectral stats/fit_statistics maps/core
maps/region/ndmap utils/roots
""".split()
_CHECKS = tuple(
    (owner, key, getattr(owner, key))
    for owner, keys in (
        (Estimator, ("_fcn",)),
        (Selection, ("ts_known_bkg", "_apply_null_hypothesis", "_restore_status")),
        (Datasets, ("_to_asimov_datasets", "stat_sum")),
        (
            SpectrumDatasetOnOff,
            (
                "_to_asimov_dataset",
                "npred_signal",
                "stat_sum_likelihood",
                "alpha",
                "background",
                "mask",
            ),
        ),
        (MapEvaluator, ("compute_npred", "renorm", "parameter_norm_only_changed")),
        (Parameter, ("value", "error", "transform")),
        (RegionNDMap, ("stack", "_arithmetics")),
        (stats, ("wstat", "get_wstat_mu_bkg", "get_wstat_gof_terms")),
        (parameter, ("ts_to_sigma_sensitivity",)),
        (roots, ("root_scalar",)),
    )
    for key in keys
)


def _profile():
    if (
        _PREDICT is None
        or (gammapy.__version__, astropy.__version__, np.__version__, scipy.__version__)
        != ("2.2", "7.2.4", "2.5.5", "1.18.1")
        or parameter.find_roots is not _FIND
        or roots.find_roots is not _FIND
        or type(_SEARCH) is not FunctionType
        or _SEARCH.__globals__ is not vars(parameter)
        or type(_TS) is not FunctionType
        or _TS.__code__.co_qualname != "NestedModelSelection.ts_asimov"
        or _SEARCH.__code__.co_qualname
        != "ParameterSensitivityEstimator.parameter_matching_significance"
    ):
        return False
    try:
        base = Path(gammapy.__file__).parent
        digest = hashlib.sha256()
        for path in _FILES:
            digest.update((base / (path + ".py")).read_bytes())
    except (OSError, TypeError):
        return False
    return digest.hexdigest() == "44d340a7a50a5975cef11737c89b2f8f1ceb6629cbe4e0b87d1ab3f6c9dd0c0b"


def _standard():
    return (
        maps.USE_NPRED_CACHE is True
        and parameter.find_roots is _LOCAL_FIND.get()
        and roots.find_roots is _FIND
        and getattr(_native, "asimov_counts", None) is _PREDICT
        and _native.short_stack_fp_supported()
        and np.geterr() == dict(divide="warn", over="warn", invalid="warn", under="ignore")
        and np.geterrcall() is None
        and np.getbufsize() == 8192
        and all(getattr(o, k, None) is v for o, k, v in _CHECKS)
    )


def _plain_map(m, shape):
    return (
        type(m) is RegionNDMap
        and type(m.geom) is RegionGeom
        and type(m.data) is np.ndarray
        and m.data.shape == shape
        and m.unit == u.one
        and type(m.meta) is dict
    )


def _prepare(datasets, p):
    # Only read after a successful nonzero reference trial. It has already
    # exercised the geometries, units, covariance setters and null hypothesis.
    if (
        type(datasets._datasets) is not list
        or not 1 <= len(datasets) <= 1024
        or datasets._penalties is not None
        or p.prior is not None
        or p.frozen
        or p.name != "norm"
        or p.scale_transform != "lin"
        or p.unit != u.one
        or not (math.isfinite(p.error) and 0 <= p.error <= 1e30)
        or math.sqrt(p.error**2) != p.error
    ):
        return None
    inputs, templates, backgrounds, anchors = [], [], [], []
    shape = None
    for d in datasets:
        if (
            type(d) is not SpectrumDatasetOnOff
            or d._fit_statistic is not stats.WStatFitStatistic
            or d.mask_fit is not None
            or type(d.models) is not DatasetModels
            or len(d.models) != 1
            or d.models._penalties is not None
            or type(d.evaluators) is not dict
            or len(d.evaluators) != 1
            or any(k in vars(d) for k in ("_to_asimov_dataset", "npred_signal"))
        ):
            return None
        e = next(iter(d.evaluators.values()))
        model = d.models[0]
        if (
            type(e) is not MapEvaluator
            or e.model is not model
            or type(model) is not SkyModel
            or model.spatial_model is not None
            or model.temporal_model is not None
            or type(model.spectral_model) is not ScaleSpectralModel
            or model.spectral_model.norm is not p
            or len(model.parameters) != 1
            or model.parameters[0] is not p
            or e.contributes is not True
            or e.use_cache is not True
            or e.needs_update
            or e._norm_idx != 0
            or "compute_npred" in vars(e)
            or "renorm" in vars(e)
        ):
            return None
        prev, current = e._cached_parameter_values_previous, e._cached_parameter_values
        if (
            any(
                type(a) is not np.ndarray or a.shape != (1,) or a.dtype != np.float64
                for a in (prev, current)
            )
            or current[0] != 0.0
        ):
            return None
        cache = e._computation_cache
        if shape is None:
            shape = cache.data.shape
            if len(shape) != 3 or shape[1:] != (1, 1) or not 1 <= shape[0] <= 1024:
                return None
        zero = vars(e).get("_compute_npred")
        if not all(
            _plain_map(m, shape)
            for m in (
                cache,
                zero,
                d.mask_safe,
                d.acceptance,
                d.acceptance_off,
                d.counts_off,
                d.counts,
            )
        ):
            return None
        if (
            cache.data.dtype != np.float64
            or cache.meta
            or np.any(zero.data != 0)
            or d.mask_safe.data.dtype != np.bool_
            or any(
                m.data.dtype.kind not in "fiu" or m.data.itemsize > 8
                for m in (d.acceptance, d.acceptance_off, d.counts_off, d.counts)
            )
        ):
            return None
        alpha = d.alpha.data
        off = d.counts_off.data
        if (
            alpha.dtype != np.float64
            or not np.all((alpha > 0) & (alpha <= 1e10))
            or not np.all((off >= 0) & (off <= 1e20))
        ):
            return None
        background = d.background.data
        if background.dtype != np.float64:
            return None
        inputs.append((off, alpha, d.mask_safe.data))
        anchors.append(prev[0])
        templates.append(cache.data)
        backgrounds.append(background)
    return (
        np.stack(templates).ravel(),
        np.stack(backgrounds).ravel(),
        np.array(anchors),
        inputs,
        np.zeros(shape, dtype=np.float64),
    )


def _statistic(plan, norm):
    template, background, anchors, inputs, zero = plan
    blocks = _PREDICT(template, background, anchors, norm)
    if blocks is None:
        return None
    signal, counts = blocks.reshape(2, len(inputs), *zero.shape)
    # Use the original log, mask traversal and per-observation reductions.
    # Joining bins across observations can change NumPy's reduction order.
    totals = []
    for null in (False, True):
        total = 0.0
        for i, (off, alpha, mask) in enumerate(inputs):
            terms = stats.wstat(counts[i], off, alpha, zero if null else signal[i])
            total += np.sum(np.nan_to_num(terms)[mask])
        totals.append(total + 0.0)
    return totals[1] - totals[0]


class _Search:
    def __init__(self, estimator, datasets):
        self.test = estimator.test
        self.parameter = estimator.parameter
        self.datasets = datasets
        self.plan = None
        self.proposal = None
        self.batch = None
        self.declined = False

    def trial(self):
        p = self.parameter
        value = p.value
        if self.plan is not None and _standard():
            entry = self.batch.get(value) if self.batch is not None else None
            result = entry[0] if entry is not None else _statistic(self.plan, value)
            if result is not None:
                # _apply_null_hypothesis and _restore_status finish with the
                # scalar float value, a recalculated factor and frozen=False.
                p.value = value
                record_dispatch(_OP, "rust", "grid" if entry is not None else "normalization")
                return result
        self.plan = None
        self.batch = None
        result = _TS(self.test, self.datasets)
        record_dispatch(_OP, "gammapy", "reference")
        if value > 0 and not self.declined:
            self.declined = True
            try:
                if _standard():
                    plan = _prepare(self.datasets, p)
                    if plan is not None:
                        check = _statistic(plan, value)
                        if (
                            type(check) is type(result) is np.float64
                            and check.tobytes() == result.tobytes()
                        ):
                            self.plan = plan
                            self.declined = False
                            if self.proposal is not None:
                                from ._gammapy_grid import prepare

                                self.batch = prepare(plan, self.proposal, value, result)
                                self.proposal = None
            except (AttributeError, ValueError, IndexError, TypeError, ArithmeticError):
                # A failed optional probe cannot replace a successful reference trial.
                pass
        return result


def _eligible(est, datasets):
    return (
        type(est) is Estimator
        and type(datasets) is Datasets
        and type(vars(est).get("parameter")) is Parameter
        and type(vars(est).get("test")) is Selection
        and type(vars(est.test).get("parameters")) is list
        and len(est.test.parameters) == 1
        and est.test.parameters[0] is est.parameter
        and type(vars(est.test).get("null_values")) is list
        and len(est.test.null_values) == 1
        and type(est.test.null_values[0]) in (int, float)
        and est.test.null_values[0] == 0
        and "_fcn" not in vars(est)
        and "_to_asimov_datasets" not in vars(datasets)
        and not any(
            k in vars(est.test)
            for k in ("ts_asimov", "ts_known_bkg", "_apply_null_hypothesis", "_restore_status")
        )
        and sys.gettrace() is None
        and sys.getprofile() is None
        and _standard()
    )


@contextmanager
def scope(*, batch=False):
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or Estimator.parameter_matching_significance is not _SEARCH
        or Selection.ts_asimov is not _TS
        or not _profile()
    ):
        yield
        return
    if batch is True:
        from . import _gammapy_grid

        batch = _gammapy_grid.available()
    owner = object()

    def active():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and Estimator.parameter_matching_significance is search
            and Selection.ts_asimov is evaluate
            and acceleration_enabled()
        )

    @wraps(_SEARCH)
    def search(*args, **kwargs):
        if active() and len(args) == 2 and not kwargs and _eligible(*args):
            work = _Search(*args)
            token = _CURRENT.set(work)
            try:
                if batch is True and parameter.find_roots is _FIND:
                    return _gammapy_grid.scan(work, _SEARCH, *args)
                return _SEARCH(*args)
            finally:
                _CURRENT.reset(token)
        return _SEARCH(*args, **kwargs)

    @wraps(_TS)
    def evaluate(*args, **kwargs):
        work = _CURRENT.get()
        if (
            work is not None
            and len(args) == 2
            and not kwargs
            and args[0] is work.test
            and args[1] is work.datasets
            and active()
        ):
            return work.trial()
        return _TS(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        Estimator.parameter_matching_significance = search
        Selection.ts_asimov = evaluate
        yield
    finally:
        _ACTIVE.reset(token)
        if Estimator.parameter_matching_significance is search:
            Estimator.parameter_matching_significance = _SEARCH
        if Selection.ts_asimov is evaluate:
            Selection.ts_asimov = _TS
