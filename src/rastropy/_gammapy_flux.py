"""Fixed reference fluxes and per-bin statistics inside a single Gammapy Fit.run."""

import hashlib
import warnings
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

import gammapy
import numpy as np
from astropy import units as u
from gammapy.datasets import Datasets, FluxPointsDataset
from gammapy.estimators import FluxPoints
from gammapy.maps import RegionGeom, RegionNDMap
from gammapy.modeling import Fit, Parameter, fit
from gammapy.modeling.models import (
    ExpCutoffPowerLawSpectralModel,
    PowerLawSpectralModel,
    SkyModel,
    cube,
)
from gammapy.modeling.models.core import DatasetModels
from gammapy.stats import fit_statistics as stats
from scipy.interpolate import BSpline, interp1d

from . import _gammapy_sensitivity as common
from . import _native
from ._config import record_dispatch

_KERNEL = getattr(_native, "flux_statistics", None)
_RUN = Fit.run
_OP = "gammapy.FluxPointsDataset.stat_array"
_MODELS = (PowerLawSpectralModel, ExpCutoffPowerLawSpectralModel)
_FITS = {
    "chi2": stats.Chi2FitStatistic,
    "distrib": stats.Chi2AsymmetricErrorFitStatistic,
    "profile": stats.ProfileFitStatistic,
}
_METHODS = {cls: vars(cls)["stat_array_dataset"] for cls in _FITS.values()}
_UNIT = u.Unit("cm-2 s-1 TeV-1")
_FILES = (
    "datasets/flux_points",
    "estimators/map/core",
    "estimators/points/core",
    "maps/axes",
    "maps/region/geom",
    "utils/interpolation",
)
_CHECKS = tuple(
    (cls, key, getattr(cls, key))
    for cls, names in (
        (FluxPointsDataset, ("flux_pred", "stat_sum_likelihood", "_energy_bounds")),
        (
            FluxPoints,
            ("dnde", "dnde_ref", "dnde_err", "dnde_errn", "dnde_errp", "dnde_ul", "is_ul"),
        ),
        (SkyModel, ("__init__", "_check_unit", "evaluate_geom")),
        (cube, ("make_name",)),
        (stats, ("erfc",)),
        (interp1d, ("__call__", "_call_spline", "_call_nan_spline")),
        (BSpline, ("__call__",)),
        *((m, ("__call__", "evaluate")) for m in _MODELS),
    )
    for key in names
)


def available():
    if (
        _KERNEL is None
        or Fit.run is not _RUN
        or getattr(_native, "flux_statistics", None) is not _KERNEL
    ):
        return False
    digest = hashlib.sha256()
    try:
        for path in _FILES:
            digest.update((Path(gammapy.__file__).parent / (path + ".py")).read_bytes())
    except (TypeError, OSError):
        return False
    return digest.hexdigest() == "f384c5653ae7c866f6086d56b9ebf59dc614148e6eb5c5b15428b0d2943f7022"


def _same(unit, expected):
    # Unit equality alone admits tiny conversion factors around one.
    return unit == expected and unit._to(expected) == 1.0


def _plain(model):
    if (
        type(model) is not SkyModel
        or model.spatial_model is not None
        or model.temporal_model is not None
        or type(model.spectral_model) not in _MODELS
    ):
        return False
    s = model.spectral_model
    return (
        "evaluate" not in vars(s)
        and all(type(p) is Parameter and p.prior is None for p in s.parameters)
        and _same(s.amplitude.unit, _UNIT)
        and _same(s.reference.unit, u.TeV)
        and _same(s.index.unit, u.one)
        and (
            type(s) is PowerLawSpectralModel
            or (_same(s.lambda_.unit, u.TeV**-1) and _same(s.alpha.unit, u.one))
        )
    )


def _dataset(args, kwargs):
    if (
        not ((len(args) == 2 and not kwargs) or (len(args) == 1 and kwargs.keys() == {"datasets"}))
        or type(args[0]) is not Fit
        or not common._standard()
    ):
        return None
    fitter = args[0]
    datasets = args[1] if len(args) > 1 else kwargs.get("datasets")
    if type(datasets) is FluxPointsDataset:
        datasets = [datasets]
    if type(datasets) is Datasets:
        if datasets._penalties is not None:
            return None
        datasets = datasets._datasets
    if type(datasets) not in (list, tuple) or len(datasets) != 1:
        return None
    d = datasets[0]
    if (
        type(d) is not FluxPointsDataset
        or type(d.data) is not FluxPoints
        or type(d._models) is not DatasetModels
        or d._models._penalties is not None
        or len(d.models) != 1
        or not _plain(d.models[0])
        or not _plain(d.data.reference_model)
        or d._fit_statistic is not _FITS.get(d.stat_type)
        or d._fit_statistic not in _METHODS
        or vars(d._fit_statistic).get("stat_array_dataset") is not _METHODS[d._fit_statistic]
        or "flux_pred" in vars(d)
        or fitter.store_trace is not False
        or fitter.backend != "minuit"
        or fitter.optimize_opts != {"backend": "minuit"}
        or fitter.covariance_opts != {"backend": "minuit"}
        or fit.Registry.register["optimize"]["minuit"] is not fit.optimize_iminuit
        or fit.Registry.register["covariance"]["minuit"] is not fit.covariance_iminuit
        or not all(getattr(obj, key, None) is before for obj, key, before in _CHECKS)
    ):
        return None
    # Shared parameters would make the observations change with the trial.
    fitted = {id(p) for p in d.models[0].spectral_model.parameters}
    if any(id(p) in fitted for p in d.data.reference_spectral_model.parameters):
        return None
    return d


def _splines(d, n):
    bank = d._profile_interpolators
    if type(bank) is not np.ndarray or bank.shape != (n,) or bank.dtype != object:
        return None
    indices = []
    rows = []
    width = None
    for i, f in enumerate(bank):
        if type(f) is not interp1d or f._kind != "spline" or not f._extrapolate or f.axis != 0:
            return None
        if f._call is interp1d._call_nan_spline:
            continue
        if f._call is not interp1d._call_spline or type(f._spline) is not BSpline:
            return None
        spline = f._spline
        knots, coef = spline.t, spline.c
        m = len(coef)
        if (
            spline.k != 2
            or spline.extrapolate is not True
            or not 3 <= m <= 1024
            or (width is not None and width != m)
            or n * (2 * m + 3) > 33_554_432
            or knots.shape != (m + 3,)
            or coef.shape != (m, 1)
            or any(type(a) is not np.ndarray or a.dtype != np.float64 for a in (knots, coef))
            or not np.all(np.diff(knots[2:-2]) >= 1e-20)
            or not np.all(knots[:2] == knots[2])
            or not np.all(knots[-2:] == knots[-3])
        ):
            return None
        width = m
        indices.append(i)
        rows.append(np.concatenate((knots, coef[:, 0])))
    if not indices:
        return None
    return np.array(indices), np.stack(rows)


class _Plan:
    def __init__(self, d, first):
        self.kind = d.stat_type
        self.model = d.models[0].spectral_model
        self.base = first.copy()
        self.energy = d.data.geom.as_energy_true.get_coord(sparse=True)["energy_true"]
        self.upper = None
        n = first.size
        if (
            not _same(self.energy.unit, u.TeV)
            or self.energy.shape != first.shape
            or self.energy.dtype != np.float64
            or not np.all((self.energy.value >= 1e-6) & (self.energy.value <= 1e6))
        ):
            raise ValueError("unsupported energy grid")
        if self.kind == "profile":
            self.ref = d.data.dnde_ref
            if not _same(self.ref.unit, _UNIT) or self.ref.shape != first.shape:
                raise ValueError("unsupported reference")
            self.indices, self.rows = _splines(d, n)
            return

        def flux(name):
            a = getattr(d.data, name)
            if (
                type(a) is not RegionNDMap
                or not _same(a.unit, _UNIT)
                or type(a.data) not in (np.ndarray, np.ma.MaskedArray)
                or a.data.shape != first.shape
                or a.data.dtype != np.float64
            ):
                raise ValueError("unsupported flux")
            # Chi2 reads map.quantity, which may expose the data underlying a
            # masked FITS column. Distrib instead operates on the map data.
            values = a.data
            if self.kind == "chi2" and type(values) is np.ma.MaskedArray:
                values = a.quantity.value
            if type(values) is not np.ndarray or values.dtype != np.float64:
                raise ValueError("unsupported flux values")
            return values.ravel()

        observed = flux("dnde")
        error = flux("dnde_err")
        if np.isinf(observed).any():
            raise ValueError("infinite observation")
        negative = positive = error
        if self.kind == "distrib":
            if "norm_errn" in d.data._data and "norm_errp" in d.data._data:
                negative = flux("dnde_errn")
                positive = flux("dnde_errp")
                negative = np.where(np.isnan(negative), error, negative)
                positive = np.where(np.isnan(positive), error, positive)
            upper = d.data.is_ul.data
            if type(upper) is not np.ndarray or upper.dtype != bool or upper.shape != first.shape:
                raise ValueError("unsupported upper limits")
            if upper.any():
                self.upper = upper.ravel()
                self.limit = flux("dnde_ul")[self.upper]
        self.indices = np.flatnonzero(~np.isnan(observed))
        self.rows = np.column_stack([a[self.indices] for a in (observed, negative, positive)])

    def calculate(self):
        s = self.model
        # The constructor normally checks units at 1 TeV on every prediction.
        # Restrict the fitted parameters to keep that discarded evaluation finite.
        if not (
            -12 <= s.index.value <= 12
            and 0.01 <= s.reference.value <= 100
            and abs(s.amplitude.value) <= 1e10
            and (
                type(s) is PowerLawSpectralModel
                or (s.alpha.value == 1.0 and -100 <= s.lambda_.value <= 1e4)
            )
        ):
            return None
        prediction = 0.0 + s(self.energy)
        if self.kind == "profile":
            x = (prediction / self.ref).to_value("")
        else:
            x = prediction.to_value(_UNIT)
        if type(x) is not np.ndarray or x.dtype != np.float64 or not np.isfinite(x).all():
            return None
        x = x.ravel()
        values = _KERNEL(self.rows, x[self.indices])
        if values is None:
            return None
        out = self.base.copy()
        out.flat[self.indices] = values
        if self.upper is not None:
            loc = self.limit
            erfc = stats.erfc
            out.flat[self.upper] = 2 * np.log(
                (erfc((loc - x[self.upper]) / loc) / 2) / (erfc((loc - 0) / loc) / 2)
            )
            out[np.isnan(out)] = 0
        return out


def _prepare(d, first):
    if (
        type(first) is not np.ndarray
        or first.dtype != np.float64
        or not 1 <= first.size <= 1_048_576
        or first.shape != (first.size, 1, 1)
        or type(d.data.geom) is not RegionGeom
        or d.data.geom.axes.names != ["energy"]
    ):
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        plan = _Plan(d, first)
        value = plan.calculate()
    return plan if value is not None and value.tobytes() == first.tobytes() else None


_DECLINE = (AttributeError, ArithmeticError, KeyError, IndexError, TypeError, ValueError, Warning)


@contextmanager
def trials(active, args, kwargs):
    try:
        target = _dataset(args, kwargs)
    except _DECLINE:
        target = None
    if target is None:
        yield
        return
    cls = target._fit_statistic
    original = _METHODS[cls]
    plan = None
    attempted = False

    @classmethod
    @wraps(original.__func__)
    def compute(*a, **kw):
        nonlocal plan, attempted
        if (
            len(a) != 2
            or kw
            or a[0] is not cls
            or a[1] is not target
            or vars(cls).get("stat_array_dataset") is not compute
            or not active()
            or getattr(_native, "flux_statistics", None) is not _KERNEL
            or not common._standard()
        ):
            return original.__func__(*a, **kw)
        if plan is not None:
            try:
                with np.errstate(divide="raise", over="raise", invalid="raise"):
                    value = plan.calculate()
            except _DECLINE:
                value = None
            if value is not None:
                cube.make_name()
                record_dispatch(_OP, "rust", target.stat_type)
                return value
        result = original.__func__(*a, **kw)
        record_dispatch(_OP, "gammapy", target.stat_type)
        if not attempted:
            attempted = True
            try:
                plan = _prepare(target, result)
            except _DECLINE:
                plan = None
        return result

    try:
        cls.stat_array_dataset = compute
        yield
    finally:
        plan = None
        if vars(cls).get("stat_array_dataset") is compute:
            cls.stat_array_dataset = original
