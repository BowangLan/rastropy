"""WStat trials in private, synchronous Gammapy solvers."""

import hashlib
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

import gammapy
import numpy as np
from astropy import units as u
from gammapy.datasets import Datasets, SpectrumDatasetOnOff
from gammapy.datasets.evaluator import MapEvaluator
from gammapy.modeling import Fit, Parameter, fit
from gammapy.modeling.models import ScaleSpectralModel, SkyModel
from gammapy.modeling.models.core import DatasetModels
from gammapy.stats import fit_statistics as stats

from . import _gammapy_sensitivity as sensitivity
from . import _native
from ._config import acceleration_enabled, record_dispatch

_RUN = Fit.run
_W = stats.WStatFitStatistic
_SUM = vars(_W)["stat_sum_dataset"]
_ORIGINAL = {name: getattr(Fit, name) for name in ("optimize", "confidence", "stat_profile")}
_KERNEL = getattr(_native, "wstat_profile", None)
_ACTIVE = ContextVar("gammapy_fits", default=None)
_TRIALS = ContextVar("gammapy_fit_trials", default=None)
_OP = "gammapy.WStatFitStatistic.stat_sum_dataset"
_FILES = {
    "fit": "138f2eca3bf3298de18a17246354a3b592058d1f9931b9fd69eaaef2b80fd023",
    "iminuit": "7c8ca0e6d27fd829555d1ba75baec0dbde7302d30ea7bd00c111b4881ec8b3eb",
    "scipy": "0bc23e04093ccab8f5d3d8e5026942496ef62afc153b6317d7be1ca421d7afca",
}
_SLOTS = tuple(
    (cls, name, vars(cls)[name])
    for cls, name in (
        (_W, "stat_array_dataset"),
        (MapEvaluator, "parameters_changed"),
        (MapEvaluator, "_compute_npred"),
        (fit.Registry, "get"),
    )
)


def _profile():
    if _KERNEL is None or not sensitivity._profile():
        return False
    root = Path(gammapy.__file__).parent / "modeling"
    try:
        return all(
            hashlib.sha256((root / (name + ".py")).read_bytes()).hexdigest() == expected
            for name, expected in _FILES.items()
        )
    except OSError:
        return False


class _Statistic:
    def __init__(self, columns, mask):
        self.columns = columns
        _, on, off, _ = columns
        self.on = np.where(on == 0, 0.0, -on)
        self.off = np.where(off == 0, 0.0, -off)
        self.gof = stats.get_wstat_gof_terms(on, off)
        self.mask = mask.ravel()

    def finish(self, result):
        prediction, first, source, background = result
        terms = first + self.on * np.log(source) + self.off * np.log(background)
        return prediction, np.sum((2.0 * terms + self.gof)[self.mask])


class _Trial(_Statistic):
    """One response template for one dataset during a single fit method."""

    def __init__(self, model, ev, columns, mask):
        self.ev = ev
        self.p = model.spectral_model.norm
        self.template = ev._computation_cache
        self.previous = ev._cached_parameter_values_previous
        self.anchor = self.previous[0]
        self.current = ev._cached_parameter_values
        self.prediction = ev._compute_npred
        self.private = False
        super().__init__(columns, mask)

    def live(self):
        ev = self.ev
        return (
            ev._computation_cache is self.template
            and ev._cached_parameter_values_previous is self.previous
            and ev._cached_parameter_values is self.current
            and vars(ev).get("_compute_npred") is self.prediction
        )

    def run(self):
        v = self.p.value
        if (
            type(v) is not float
            or v == 0.0
            or v == self.anchor
            or not 1e-30 <= abs(v) <= 1e30
            or not self.live()
        ):
            return None
        ratio = v / self.anchor
        result = _KERNEL(self.columns, ratio)
        if result is None:
            return None
        prediction, total = self.finish(result)
        self.publish(v, ratio, prediction)
        return total

    def publish(self, v, ratio, prediction):
        if v != self.current[0]:
            # Never recycle a map that predates this fit. Make a fresh copy
            # via Gammapy on the first change, preserving unit and geometry.
            if not self.private:
                self.prediction = self.template * ratio
                self.private = True
            else:
                self.prediction.data = prediction.reshape(self.template.data.shape).copy()
            self.current = np.array([v], dtype=np.float64)
            self.ev._cached_parameter_values = self.current
            vars(self.ev)["_compute_npred"] = self.prediction


def _prepare(d, expected):
    """Admit only after a complete Gammapy evaluation of these inputs."""
    if (
        type(expected) is not np.float64
        or d._fit_statistic is not _W
        or d.mask_fit is not None
        or type(d.models) is not DatasetModels
        or d.models._penalties is not None
        or len(d.models) != 1
        or type(d.evaluators) is not dict
        or len(d.evaluators) != 1
        or "npred_signal" in vars(d)
    ):
        return None
    ev = next(iter(d.evaluators.values()))
    model = d.models[0]
    if (
        type(ev) is not MapEvaluator
        or ev.model is not model
        or type(model) is not SkyModel
        or model.spatial_model is not None
        or model.temporal_model is not None
        or type(model.spectral_model) is not ScaleSpectralModel
        or ev.contributes is not True
        or ev.use_cache is not True
        or ev.needs_update
        or ev._norm_idx != 0
        or "compute_npred" in vars(ev)
        or "renorm" in vars(ev)
    ):
        return None
    p = model.spectral_model.norm
    if (
        type(p) is not Parameter
        or len(model.parameters) != 1
        or model.parameters[0] is not p
        or p.prior is not None
        or p.scale_transform != "lin"
        or p.unit != u.one
        or type(p.value) is not float
        or not 1e-30 <= abs(p.value) <= 1e30
    ):
        return None
    prev, current = ev._cached_parameter_values_previous, ev._cached_parameter_values
    if (
        any(
            type(a) is not np.ndarray or a.shape != (1,) or a.dtype != np.float64
            for a in (prev, current)
        )
        or not 1e-30 <= abs(prev[0]) <= 1e30
        or current[0] != p.value
    ):
        return None
    template = ev._computation_cache
    cached = vars(ev).get("_compute_npred")
    if type(template) is not sensitivity.RegionNDMap or type(template.data) is not np.ndarray:
        return None
    shape = template.data.shape
    maps = (d.counts, d.counts_off, d.acceptance, d.acceptance_off)
    if (
        len(shape) != 3
        or shape[1:] != (1, 1)
        or not 1 <= shape[0] <= (1 << 20)
        or not all(sensitivity._plain_map(m, shape) for m in (*maps, d.mask_safe, template, cached))
        or any(m.data.dtype.kind not in "fiu" or m.data.itemsize > 8 for m in maps)
        or d.mask_safe.data.dtype != np.bool_
        or template.data.dtype != np.float64
        or cached.data.dtype != np.float64
        or template.meta
    ):
        return None
    # The reference evaluation has already emitted any division warnings.
    with np.errstate(over="ignore"):
        alpha = d.alpha.data
    if alpha.dtype != np.float64:
        return None
    columns = np.stack(
        [m.ravel() for m in (template.data, d.counts.data, d.counts_off.data, alpha)],
        dtype=np.float64,
    )
    result = _KERNEL(columns, p.value / prev[0])
    if result is None:
        return None
    plan = _Trial(model, ev, columns, d.mask_safe.data)
    prediction, total = plan.finish(result)
    if prediction.tobytes() != cached.data.tobytes() or total.tobytes() != expected.tobytes():
        return None
    return plan


def _admit(name, args, kwargs):
    if not args or type(args[0]) is not Fit:
        return None
    fitter = args[0]
    datasets = args[1] if len(args) > 1 else kwargs.get("datasets")
    if (
        type(datasets) is not Datasets
        or type(datasets._datasets) is not list
        or not 1 <= len(datasets) <= 1024
        or datasets._penalties is not None
        or fitter.store_trace is not False
        or any(
            type(d) is not SpectrumDatasetOnOff
            or type(d._models) is not DatasetModels
            or len(d._models) != 1
            or type(d._models[0]) is not SkyModel
            or type(d._models[0].spectral_model) is not ScaleSpectralModel
            or d._fit_statistic is not _W
            for d in datasets
        )
        or not sensitivity._standard()
        or any(vars(cls).get(key) is not val for cls, key, val in _SLOTS)
    ):
        return None
    if name == "optimize":
        if (
            type(fitter.optimize_opts) is not dict
            or type(fitter.optimize_opts.get("backend")) is not str
            or fitter.optimize_opts != {"backend": "minuit"}
            or fit.Registry.register["optimize"]["minuit"] is not fit.optimize_iminuit
        ):
            return None
    elif name == "confidence":
        if (
            type(fitter.confidence_opts) is not dict
            or type(fitter.confidence_opts.get("backend")) is not str
            or fitter.confidence_opts != {"backend": "scipy"}
            or fit.Registry.register["confidence"]["scipy"] is not fit.confidence_scipy
        ):
            return None
    elif (args[3] if len(args) > 3 else kwargs.get("reoptimize", False)) is not False:
        return None
    return {id(d): None for d in datasets}


@contextmanager
def scope(*, flux_points=False, joint=False, batch=False, minuit_batch=False):
    if type(minuit_batch) is not bool:
        raise TypeError("minuit_batch must be a bool")
    if type(batch) is not bool:
        raise TypeError("batch must be a bool")
    if type(joint) is not bool:
        raise TypeError("joint must be a bool")
    if type(flux_points) is not bool:
        raise TypeError("flux_points must be a bool")
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or Fit.run is not _RUN
        or vars(_W).get("stat_sum_dataset") is not _SUM
        or any(vars(Fit).get(k) is not v for k, v in _ORIGINAL.items())
        or not _profile()
    ):
        yield
        return
    owner = object()

    def active():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and sys.gettrace() is None
            and sys.getprofile() is None
            and Fit.run is wrappers.get("run", _RUN)
            and vars(_W).get("stat_sum_dataset") is calculate
            and getattr(_native, "wstat_profile", None) is _KERNEL
            and all(vars(Fit).get(k) is v for k, v in wrappers.items())
        )

    allow_joint = False
    if batch or minuit_batch:
        from . import _gammapy_batch

    def protect(name, original):
        @wraps(original)
        def method(*args, **kwargs):
            if active() and _TRIALS.get() is None:
                try:
                    plans = _admit(name, args, kwargs)
                    if plans is None and allow_joint and name == "stat_profile":
                        plans = response.profile(args, kwargs)
                except (AttributeError, IndexError, KeyError, TypeError, ValueError):
                    plans = None
                if plans is not None:
                    token = _TRIALS.set(plans)
                    try:
                        optimize = name == "optimize"
                        if type(plans) is dict and (minuit_batch if optimize else batch):
                            with _gammapy_batch.trials(
                                active, plans, args, kwargs, optimize=optimize
                            ):
                                return original(*args, **kwargs)
                        return original(*args, **kwargs)
                    finally:
                        plans.clear()
                        _TRIALS.reset(token)
            return original(*args, **kwargs)

        return method

    @classmethod
    @wraps(_SUM.__func__)
    def calculate(*args, **kwargs):
        plans = _TRIALS.get()
        if (
            plans is None
            or len(args) != 2
            or kwargs
            or args[0] is not _W
            or id(args[1]) not in plans
            or not active()
        ):
            return _SUM.__func__(*args, **kwargs)
        d = args[1]
        if joint and type(plans) is response.Observations:
            return plans.total(d, _SUM.__func__)
        plan = plans[id(d)]
        if plan is not None:
            result = plan.run()
            if result is not None:
                record_dispatch(_OP, "rust", "profile")
                return result
        result = _SUM.__func__(*args, **kwargs)
        record_dispatch(_OP, "gammapy", "reference")
        try:
            plans[id(d)] = _prepare(d, result)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, ArithmeticError):
            plans[id(d)] = None
        return result

    wrappers = {k: protect(k, v) for k, v in _ORIGINAL.items()}
    originals = _ORIGINAL.copy()
    if flux_points or joint:
        from . import _gammapy_flux as flux

        if joint:
            from . import _gammapy_joint as response
        if flux.available():
            allow_joint = joint and response.available()

            @wraps(_RUN)
            def run(*args, **kwargs):
                if active() and _TRIALS.get() is None:
                    if allow_joint:
                        plans = response.admit(args, kwargs)
                        if plans is not None:
                            token = _TRIALS.set(plans)
                            try:
                                return _RUN(*args, **kwargs)
                            finally:
                                plans.clear()
                                _TRIALS.reset(token)
                    if flux_points:
                        with flux.trials(active, args, kwargs):
                            return _RUN(*args, **kwargs)
                return _RUN(*args, **kwargs)

            originals["run"] = _RUN
            wrappers["run"] = run
    token = _ACTIVE.set(owner)
    try:
        for name, method in wrappers.items():
            setattr(Fit, name, method)
        _W.stat_sum_dataset = calculate
        yield
    finally:
        _ACTIVE.reset(token)
        for name, method in wrappers.items():
            if vars(Fit).get(name) is method:
                setattr(Fit, name, originals[name])
        if vars(_W).get("stat_sum_dataset") is calculate:
            _W.stat_sum_dataset = _SUM
