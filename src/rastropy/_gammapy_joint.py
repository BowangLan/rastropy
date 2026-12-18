"""Shared integrals and separate responses for point-source ON/OFF fits."""

import hashlib
import warnings
from pathlib import Path

import gammapy
import numpy as np
from astropy import units as u
from gammapy.datasets import Datasets, SpectrumDatasetOnOff, evaluator
from gammapy.datasets.evaluator import MapEvaluator
from gammapy.irf.edisp import EDispKernel
from gammapy.maps import RegionGeom, RegionNDMap
from gammapy.modeling import Fit, fit
from gammapy.modeling.models import SpectralModel
from gammapy.modeling.models.core import DatasetModels

from . import _gammapy_fits as fits
from . import _gammapy_flux as flux
from . import _gammapy_sensitivity as common
from ._config import record_dispatch

_FILES = {
    "datasets/utils": "204b863aeea1c3dc2999c0661e4c7ed20cf9f0473f5f0e619fc8d2ff38274310",
    "irf/edisp/kernel": "f5cf242cf757cce3aea882e0e77bc17f0383e56f4e10ad7cce0d3b092c032cbe",
    "modeling/utils": "d500ccc7238ab9e44e235b55159ffd487abba41a336c511bfd4b83d0f18be984",
}
_METHODS = (
    MapEvaluator.compute_flux_psf_convolved,
    MapEvaluator.apply_exposure,
    MapEvaluator.apply_edisp,
)
_CHECKS = tuple(
    (owner, k, getattr(owner, k))
    for owner, keys in (
        (
            MapEvaluator,
            (
                "compute_flux_spectral",
                "compute_npred",
                "methods_sequence",
                "parameter_norm_only_changed",
                *(f.__name__ for f in _METHODS),
            ),
        ),
        (SpectralModel, ("integral",)),
        (evaluator, ("apply_edisp",)),
        (RegionNDMap, ("stack", "quantity", "data")),
        (EDispKernel, ("pdf_matrix",)),
        (SpectrumDatasetOnOff, ("alpha", "mask", "npred_signal")),
    )
    for k in keys
)
_INTEGRAL = "gammapy.MapEvaluator.compute_flux_spectral"
_REASON = "joint spectrum"


def available():
    try:
        root = Path(gammapy.__file__).parent
        return all(
            hashlib.sha256((root / (name + ".py")).read_bytes()).hexdigest() == h
            for name, h in _FILES.items()
        )
    except (TypeError, OSError):
        return False


def admit(args, kwargs):
    try:
        if not (
            (len(args) == 2 and not kwargs) or (len(args) == 1 and kwargs.keys() == {"datasets"})
        ):
            return None
        f = args[0]
        data = args[1] if len(args) == 2 else kwargs["datasets"]
        if type(f) is not Fit:
            return None
        if type(data) is Datasets and data._penalties is None:
            data = data._datasets
        if (
            type(data) is not list
            or not 2 <= len(data) <= 1024
            or any(type(d) is not SpectrumDatasetOnOff for d in data)
            or len(set(map(id, data))) != len(data)
            or not common._standard()
            or f.store_trace is not False
            or f.backend != "minuit"
            or f.optimize_opts != {"backend": "minuit"}
            or f.covariance_opts != {"backend": "minuit"}
            or fit.Registry.register["optimize"]["minuit"] is not fit.optimize_iminuit
            or fit.Registry.register["covariance"]["minuit"] is not fit.covariance_iminuit
            or not all(getattr(o, k, None) is v for o, k, v in (*_CHECKS, *flux._CHECKS))
            or any(vars(c).get(k) is not v for c, k, v in fits._SLOTS)
        ):
            return None
        model = data[0]._models[0]
        if not flux._plain(model) or "integral" in vars(model.spectral_model):
            return None
        for d in data:
            if (
                type(d._models) is not DatasetModels
                or d._models._penalties is not None
                or len(d._models) != 1
                or d._models[0] is not model
                or d._fit_statistic is not fits._W
                or d.mask_fit is not None
                or "npred_signal" in vars(d)
            ):
                return None
        return Observations(data, model)
    except flux._DECLINE:
        return None


def profile(args, kwargs):
    """Only a fixed one-dimensional scan of an actual model parameter."""
    if not 1 <= len(args) <= 4 or kwargs.keys() - {"datasets", "parameter", "reoptimize"}:
        return None
    named = dict(zip(("datasets", "parameter", "reoptimize"), args[1:]))
    if named.keys() & kwargs.keys():
        return None
    named.update(kwargs)
    p = named.get("parameter")
    if type(p) is not fits.Parameter or named.get("reoptimize", False) is not False:
        return None
    scan = p._scan_values
    if (
        type(scan) is not np.ndarray
        or scan.dtype != np.float64
        or scan.ndim != 1
        or not 2 <= scan.size <= 65536
        or not np.isfinite(scan).all()
    ):
        return None
    group = admit((args[0], named.get("datasets")), {})
    if group is not None and any(q is p for q in group.model.parameters):
        return group
    return None


class Observations(dict):
    """A fit owns one spectral grid. Mismatched observations stay with Gammapy."""

    def __init__(self, data, model):
        super().__init__((id(d), None) for d in data)
        self.model = model
        self.edges = None
        self.key = None
        self.integral = None

    def lookup(self, ds):
        if (
            type(ds) is Datasets
            and ds._penalties is None
            and type(ds._datasets) is list
            and len(ds._datasets) == len(self)
            and all(id(d) in self and d._models[0] is self.model for d in ds)
        ):
            return _covariance(ds, self.model)
        return None

    def value(self, ev, record):
        key = ev._cached_parameter_values.tobytes()
        if self.key == key:
            if record:
                record_dispatch(_INTEGRAL, "reuse", _REASON)
            return self.integral
        value = ev.compute_flux_spectral()
        if not np.all(np.isfinite(value.value)):
            raise ValueError("nonfinite spectrum")
        self.key, self.integral = key, value
        if record:
            record_dispatch(_INTEGRAL, "gammapy", _REASON)
        return value

    def total(self, d, original):
        plan = self[id(d)]
        if isinstance(plan, _Response) and common._standard():
            result = plan.run(self)
            if result is not None:
                record_dispatch(fits._OP, "rust", _REASON)
                return result
        expected = original(fits._W, d)
        record_dispatch(fits._OP, "gammapy", _REASON)
        if plan is None:
            self[id(d)] = False
            try:
                with (
                    warnings.catch_warnings(),
                    np.errstate(divide="raise", over="raise", invalid="raise"),
                ):
                    warnings.simplefilter("error")
                    self[id(d)] = _prepare(self, d, expected) or False
            except flux._DECLINE:
                pass
        return expected


def _prepare(group, d, expected):
    if type(expected) is not np.float64 or type(d.evaluators) is not dict or len(d.evaluators) != 1:
        return None
    ev = next(iter(d.evaluators.values()))
    if (
        type(ev) is not MapEvaluator
        or ev.model is not group.model
        or ev.needs_update
        or ev.use_cache is not True
        or ev.contributes is not True
        or ev.psf is not None
        or type(ev.edisp) is not EDispKernel
        or ev._norm_idx != 1
        or type(ev.geom) is not RegionGeom
        or ev.geom.axes.names != ["energy_true"]
        or any(k in vars(ev) for k in ("renorm", "compute_npred", "compute_flux_spectral"))
        or type(ev.methods_sequence) is not list
        or ev.methods_sequence != [fn.__get__(ev) for fn in _METHODS]
    ):
        return None
    pred = vars(ev).get("_compute_npred")
    if type(pred) is not RegionNDMap or pred is not ev._computation_cache:
        return None
    n = pred.data.size
    shape = (n, 1, 1)
    maps = (d.counts, d.counts_off, d.acceptance, d.acceptance_off)
    if (
        not 1 <= n <= 1048576
        or not all(common._plain_map(m, shape) for m in (*maps, pred, d.mask_safe))
        or pred.data.dtype != np.float64
        or pred.meta
        or any(m.data.dtype.kind not in "fiu" or m.data.itemsize > 8 for m in maps)
        or d.mask_safe.data.dtype != bool
        or d.alpha.data.dtype != np.float64
    ):
        return None
    energy = ev.geom.axes["energy_true"].edges
    m = len(energy) - 1
    # FITS-backed matrices can be big-endian, unaligned and strided.
    # NumPy reads them in their original layout. Only packed native data
    # enters the Rust profile kernel.
    matrix = ev.edisp.pdf_matrix
    exposure = ev.exposure
    if (
        not 1 <= m <= 1048576
        or not flux._same(energy.unit, u.TeV)
        or energy.dtype != np.float64
        or energy.shape != (m + 1,)
        or not np.all(np.diff(energy.value) > 0)
        or not 1e-6 <= energy.value[0] < energy.value[-1] <= 1e6
        or type(matrix) is not np.ndarray
        or matrix.shape != (m, n)
        or matrix.dtype.newbyteorder("=") not in (np.float32, np.float64)
        or type(exposure) is not RegionNDMap
        or exposure.geom is not ev.geom
        or not flux._same(exposure.unit, u.m**2 * u.s)
        or type(exposure.data) is not np.ndarray
        or exposure.data.dtype.newbyteorder("=") not in (np.float32, np.float64)
        or exposure.data.shape != (m, 1, 1)
    ):
        return None
    edges = energy.value.tobytes()
    if group.edges is None:
        group.edges = edges
    if group.edges != edges:
        return None
    cols = np.stack(
        [a.ravel() for a in (pred.data, d.counts.data, d.counts_off.data, d.alpha.data)],
        dtype=np.float64,
    )
    plan = _Response(cols, d.mask_safe.data, ev)
    # This geometry is private to the fit. Pre-existing maps may be held by users.
    plan.geom = ev.apply_edisp(ev.apply_exposure(ev.compute_flux_psf_convolved())).geom
    current = plan.project(group, False)
    result = plan.stat(current)
    if (
        result is None
        or result.tobytes() != expected.tobytes()
        or current.data.tobytes() != pred.data.tobytes()
        or current.data.strides != pred.data.strides
        or current.data.flags.num != pred.data.flags.num
    ):
        return None
    return plan


class _Response(fits._Statistic):
    def __init__(self, cols, mask, ev):
        super().__init__(cols, mask)
        self.ev = ev
        self.methods = ev.methods_sequence

    def project(self, group, record=True):
        ev = self.ev
        integrated = group.value(ev, record)
        counts = (integrated * ev.exposure.quantity).to_value("")
        # Keep NumPy's original matrix shape, dot-product order and output view.
        signal = counts.reshape(1, -1) @ ev.edisp.pdf_matrix
        values = np.moveaxis(signal.reshape(1, 1, -1), -1, 0)
        return RegionNDMap(self.geom, data=values)

    def stat(self, pred):
        self.columns[0] = pred.data.ravel()
        result = fits._KERNEL(self.columns, 1.0)
        return None if result is None else self.finish(result)[1]

    def run(self, group):
        ev = self.ev
        if ev.methods_sequence is not self.methods or ev.needs_update:
            return None

        def evaluate(previous):
            try:
                with np.errstate(divide="raise", invalid="raise", over="raise"):
                    return self.project(group)
            except flux._DECLINE:
                for fn in self.methods:
                    previous = fn(previous)
                    ev._computation_cache = previous
                return previous

        # Gammapy decides whether to compute, renormalize, return zeros or
        # reuse its cached map, and owns all parameter/cache transitions.
        try:
            ev.methods_sequence = [evaluate]
            prediction = ev.compute_npred()
        finally:
            ev.methods_sequence = self.methods
        return self.stat(prediction)


def _matrix(cov, pars, *, parent=False):
    from . import _gammapy_covariance as blocks

    if type(cov) is not blocks.Covariance or blocks._parameters(cov.parameters) != pars:
        return None
    a = vars(cov).get("_data")
    if (
        type(a) is not np.ndarray
        or (a.dtype is not blocks._DTYPE and not (parent and a.dtype == np.int64 and not np.any(a)))
        or a.shape != (len(pars), len(pars))
        or not a.flags.owndata
        or not a.flags.aligned
        or not a.flags.writeable
        or not a.flags.c_contiguous
        or not np.all(np.abs(a) <= 1e100)
    ):
        return None
    return a


def _covariance(ds, sky):
    from . import _gammapy_covariance as blocks

    spectral = sky.spectral_model
    pars = list(spectral.parameters)
    if (
        not 3 <= len(pars) <= 5
        or len(set(map(id, pars))) != len(pars)
        or any(
            type(p.error) is not float
            or not abs(p.error) <= 1e50
            or "_set_quantity_str_float" in vars(p)
            for p in pars
        )
    ):
        return None
    parent = _matrix(ds._covariance, pars, parent=True)
    first = _matrix(sky._covariance, pars)
    second = _matrix(spectral._covariance, pars)
    if (
        parent is None
        or first is None
        or second is None
        or len({id(parent), id(first), id(second)}) != 3
        or np.any(parent.diagonal() < 0)
    ):
        return None
    # Update a scratch block first. A variance change clears its row and column
    # only outside NumPy's asymmetric tolerance. No writes on a failed check.
    result = DatasetModels([sky])
    result._covariance = blocks.Covariance(blocks.Parameters(pars))
    incoming = result._covariance._variance
    child = second.copy()
    for i in range(len(pars)):
        if not blocks._UPDATE(child, incoming[i : i + 1].reshape(1, 1), [i]):
            return None
    ids = list(range(len(pars)))
    # A new dataset can hold an integer zero matrix. Its children are always
    # float64 because get_subcovariance constructs a new Covariance.
    source = parent.astype(np.float64, copy=False)
    new_sky = blocks._EXTRACT(source, ids)
    new_spectral = blocks._EXTRACT(source, ids)
    if new_sky is None or new_spectral is None:
        return None
    result._covariance.data = parent
    # The reference synchronizes older arrays before installing both copies.
    second[:] = child
    first[:] = child
    sky._covariance.data = new_sky
    spectral._covariance.data = new_spectral
    for i, p in enumerate(pars):
        p.error = np.sqrt(parent[i, i])
    return result
