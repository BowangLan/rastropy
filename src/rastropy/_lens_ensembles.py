"""Batch emcee's ordinary map over uncorrelated hierArc FLCDM likelihoods."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import FunctionType, MethodType

import emcee
import hierarc
import numpy as np
from emcee import ensemble
from hierarc.Likelihood import cosmo_likelihood as cosmo
from hierarc.Likelihood import hierarchy_likelihood as hierarchy
from hierarc.Likelihood.LensLikelihood.ddt_dd_kde_likelihood import DdtDdKDELikelihood
from hierarc.Sampling.ParamManager import param_manager as params
from lenstronomy.Cosmo import _cosmo_interp_astropy_v5 as scalar
from scipy.linalg import lapack

from . import _flat_distance as flat
from . import _flat_models as models
from . import _lens_predictions as predict
from . import _lensing_kde as kde
from . import _native
from ._config import acceleration_enabled, record_dispatch

_SAMPLER = ensemble.EnsembleSampler
_ORIGINAL = _SAMPLER.compute_log_prob
_FUNCTION = ensemble._FunctionWrapper
_CHAIN = cosmo.CosmoLikelihood
_SAMPLE = cosmo.LensSampleLikelihood
_LENS = hierarchy.LensLikelihood
_INTERP = cosmo.CosmoInterp
_OP = "emcee.EnsembleSampler.compute_log_prob"
_ACTIVE = ContextVar("rastropy_lens_ensembles", default=None)
# Internal audit boundary for the independently reproduced numerical traces.
_TRACE = ContextVar("rastropy_lens_ensemble_trace", default=None)
_GRIDS = getattr(_native, "ensemble_grids", None)
_DENSITY = getattr(_native, "ensemble_density", None)
_NORMAL = np.random.normal
_SOLVE = lapack.dtrtrs
_SOURCES = {
    _SAMPLER: "7eed3abf94939c81e87441d9bfd8b3de617eb65dafb549b59dd9b93791f973ce",
    _CHAIN: "4cf2b51efe194603a57d7a0a707ed529889062c3577e6788d681311a4338a3f2",
    _SAMPLE: "fb89cf87454917e270d335d4b485a75ec5165f764a4d6c46105ff7259c6f3c66",
    DdtDdKDELikelihood: "b48fe41a97844aa9ce72b1311edce34be1d5dfe6871ea62bf7e9517c68ddb0c6",
    hierarchy.LensLikelihoodBase: (
        "b3b903de6e2beeccfcf9b0583fc781541a3e02244122b52aee32a1b3c83674b7"
    ),
    hierarchy.TransformedCosmography: (
        "6fa95dbf01f9fc448f3b9581b3185d6d7f40f93815017d78e403d1ba2c9a7b2d"
    ),
    hierarchy.AnisotropyScalingIFU: (
        "d7530794c66b663772e2f241cff4ecfa48d0119b9aa8afcd5bb5016059ce3485"
    ),
    params.ParamManager: "ef6325c90c7ac6305de55be95840e23b9de60caa9f5f5f8f3098b930d5f427f0",
    params.CosmoParam: "951e9a6badb34a421dbf23a71a528d5b4c79e89e0856aa8b28e7789d6df53049",
    params.SourceParam: "175e2ef514f496a25e57204146576641c6cc6ca346a2e20e0bd7fb5245f97866",
    params.KinParam: "3ad2af79b67ce730d043c602bdc54670cdca10097b1531140b15929259bc7716",
    params.LensParam: "800196685a063249f6b1ca3bbdf972f75283ded7289f6e3e73956aac150862e7",
    scalar.CosmoInterp: "f53a7e36bf597b0103fd80182d52dd325a527504e9622da80e1f02cd1145d036",
}
_METHODS = {
    _FUNCTION: "__call__",
    _CHAIN: "likelihood cosmo_instance",
    _SAMPLE: "log_likelihood",
    _LENS: "lens_log_likelihood hyper_param_likelihood log_likelihood_single log_likelihood "
    "angular_diameter_distances luminosity_distance_modulus _kwargs_init draw_lens draw_source "
    "displace_prediction _displace_ppn _displace_lambda_mst draw_anisotropy ani_scaling check_dist",
    DdtDdKDELikelihood: "log_likelihood",
    params.ParamManager: "args2kwargs cosmo",
    params.CosmoParam: "args2kwargs cosmo",
    params.LensParam: "args2kwargs",
    params.KinParam: "args2kwargs",
    params.SourceParam: "args2kwargs",
    _INTERP: "__init__ _interpolate_comoving_distance angular_diameter_distance "
    "angular_diameter_distance_z1z2",
    scalar.CosmoInterp: "_integral_comoving_distance_z1z2 _integral_comoving_distance_z1z2_scalar",
    kde._CLASS: kde._METHOD,
}
_FUNCTIONS = tuple(
    (cls, name, func, getattr(func, "__code__", None))
    for cls, names in _METHODS.items()
    for name in names.split()
    for func in [getattr(cls, name, None)]
)
_BINDINGS = (
    *kde._CHECKS,
    *predict.distances._CHECKS,
    *((np, key, func) for key, func in predict._CHECKS),
    (cosmo, "CosmoInterp", _INTERP),
    (cosmo, "np", np),
    (hierarchy, "np", np),
    (np, "random", np.random),
    (np.random, "normal", _NORMAL),
    (lapack, "dtrtrs", _SOLVE),
    (models.Model, "__init__", models._ORIGINAL),
    (models.Model, "hubble_distance", flat._HUBBLE),
    (scalar, "quad", flat.quad),
    (np, "linspace", flat._LINSPACE),
    (sys.modules[params.CosmoParam.__module__], "FlatLambdaCDM", models.Model),
    (_native, "ensemble_grids", _GRIDS),
    (_native, "ensemble_density", _DENSITY),
    (_native, "lensing_samples_match", kde._MATCH),
)
_FLAGS = (
    ("_cosmo_param", params.CosmoParam, "_ppn_sampling"),
    ("_kin_param", params.KinParam, "_anisotropy_sampling _sigma_v_systematics _log_scatter"),
    (
        "_lens_param",
        params.LensParam,
        "_lambda_mst_sampling _lambda_ifu_sampling "
        "_kappa_ext_sampling _alpha_lambda_sampling _beta_lambda_sampling _log_scatter",
    ),
    ("_source_param", params.SourceParam, "_sne_apparent_m_sampling"),
)


def _standard():
    return (
        _GRIDS is not None
        and _DENSITY is not None
        and flat._SUPPORTED
        and predict._standard()
        and kde._standard()
        and emcee.__version__ == "3.1.6"
        and hierarc.__version__ == "1.1.2"
        and getattr(_NORMAL, "__self__", None) is np.random.mtrand._rand
        and getattr(_NORMAL, "__name__", None) == "normal"
        and type(_ORIGINAL) is FunctionType
        and _ORIGINAL.__globals__ is vars(ensemble)
        and _ORIGINAL.__qualname__ == "EnsembleSampler.compute_log_prob"
        and all(
            flat._digest(sys.modules.get(cls.__module__)) == digest
            for cls, digest in _SOURCES.items()
        )
        and all(
            type(fn) is FunctionType
            and fn.__name__ == name
            and (
                flat._ordinary(fn, scalar, name)
                if cls is scalar.CosmoInterp
                else any(fn.__globals__ is vars(sys.modules[b.__module__]) for b in cls.__mro__)
            )
            for cls, name, fn, _ in _FUNCTIONS
        )
    )


def _live():
    return (
        _native.short_stack_fp_supported()
        and models._supported()
        and all(getattr(o, k, None) is v for o, k, v in _BINDINGS)
        and all(
            getattr(cls, k, None) is fn and fn.__code__ is code for cls, k, fn, code in _FUNCTIONS
        )
        and all(getattr(f, "__code__", None) is code for f, code in kde._FUNCTIONS)
        and flat.quad.__defaults__ is flat._QUAD_DEFAULTS
        and flat._quadpack._qagse is flat._QUAD_IMPL
    )


def _plain(obj, cls):
    if type(obj) is not cls or cls.__getattribute__ is not object.__getattribute__:
        return False
    state = vars(obj)
    return all(type(k) is str for k in state) and not any(k in state for k in _METHODS[cls].split())


def _matches(state, **expected):
    return all(type(state.get(k)) is type(v) and state[k] == v for k, v in expected.items())


def _number(x):
    return type(x) is float or type(x) is np.float64 or (type(x) is int and abs(x) <= 2**53)


def _parameters(manager):
    if not _plain(manager, params.ParamManager):
        return None
    for key, cls, flags in _FLAGS:
        part = vars(manager).get(key)
        if not _plain(part, cls):
            return None
        state = vars(part)
        fixed = state.get("_kwargs_fixed")
        if (
            type(fixed) is not dict
            or fixed
            or any(state.get(k) is not False for k in flags.split())
        ):
            return None
    if not _matches(vars(manager._cosmo_param), _cosmology="FLCDM"):
        return None
    anchor = vars(manager._source_param).get("_z_apparent_m_anchor")
    return anchor if _number(anchor) and 0 < anchor <= 12 else None


def _chain(sampler):
    if type(sampler) is not _SAMPLER or _SAMPLER.__getattribute__ is not object.__getattribute__:
        return None
    state = vars(sampler)
    fn = state.get("log_prob_fn")
    if (
        state.get("pool", False) is not None
        or state.get("vectorize") is not False
        or state.get("params_are_named") is not False
        or not _plain(fn, _FUNCTION)
        or not _matches(vars(fn), args=[], kwargs={})
    ):
        return None
    method = vars(fn).get("f")
    if type(method) is not MethodType or method.__func__ is not _CHAIN.likelihood:
        return None
    obj = method.__self__
    if not _plain(obj, _CHAIN):
        return None
    c = vars(obj)
    if (
        not _matches(
            c,
            _cosmology="FLCDM",
            _prior_add=False,
            _sne_evaluate=False,
            _kde_evaluate=False,
            _interpolate_cosmo=True,
        )
        or c.get("_cosmo_fixed", False) is not None
    ):
        return None
    limits = c.get("_lower_limit"), c.get("_upper_limit")
    if any(
        type(v) is not list or len(v) != 2 or not all(_number(x) and -1e9 <= x <= 1e9 for x in v)
        for v in limits
    ):
        return None
    anchor = _parameters(c.get("param"))
    stop, count = c.get("_z_max"), c.get("_num_redshift_interp")
    sample = c.get("_likelihoodLensSample")
    if (
        anchor is None
        or not _number(stop)
        or not anchor <= stop <= 12
        or type(count) is not int
        or not 16 <= count <= 4095
        or not _plain(sample, _SAMPLE)
    ):
        return None
    lenses = vars(sample).get("_lens_list")
    if type(lenses) is not list or not 1 <= len(lenses) <= 32:
        return None
    redshifts, kernels = [], []
    for lens in lenses:
        if not _plain(lens, _LENS):
            return None
        ls = vars(lens)
        if not _matches(
            ls,
            likelihood_type="DdtDdKDE",
            _anisotropy_model="NONE",
            _evalute_ani=False,
            _kappa_ext_bias=False,
            _draw_kappa=False,
            _mst_ifu=False,
            _lambda_scaling_property=0,
            _lambda_scaling_property_beta=0,
        ):
            return None
        a, b = ls.get("_z_lens"), ls.get("_z_source")
        target = ls.get("_lens_type")
        if (
            not _number(a)
            or not _number(b)
            or not 0 < a < b <= stop
            or not _plain(target, DdtDdKDELikelihood)
            or vars(target).get("_interpol") is not False
        ):
            return None
        redshifts.append((a, b, anchor))
        kernels.append(vars(target).get("_kde_likelihood"))
    return limits, np.linspace(0, stop, count + 1), np.array(redshifts, dtype="f8"), kernels


def _likelihood(kernel, distances, workers, cache):
    if not _plain(kernel, kde._CLASS) or not _matches(vars(kernel), _kde_type="scipy_gaussian"):
        return None
    pdf = vars(kernel).get("_PDF_kernel")
    if type(pdf) is not kde._KDE or kde._KDE.__getattribute__ is not object.__getattribute__:
        return None
    state = vars(pdf)
    n, d = state.get("n"), state.get("d")
    samples, factor, weights = state.get("dataset"), state.get("cho_cov"), state.get("_weights")
    if (
        type(n) is not int
        or not 128 <= n <= kde._MAX_ROWS
        or type(d) is not int
        or d != 2
        or n * len(distances) > 1 << 28
        or not kde._array(samples, (2, n), (8 * n, 8))
        or not kde._array(factor, (2, 2), kde._FACTOR_STRIDES)
        or not kde._array(state.get("covariance"), (2, 2), (16, 8))
        or not kde._array(weights, (n,), (8,))
        or not 1e-12 <= float(factor[0, 0]) <= 1e12
        or not 1e-12 <= float(factor[1, 1]) <= 1e12
        or not abs(float(factor[1, 0])) <= 1e12
        or float(factor[0, 1]) != 0.0
    ):
        return None
    # A slot is only a hint. Match both live inputs byte for byte, including
    # writes through aliases. Always read weights again in the density kernel.
    slot = id(pdf)
    entry = cache.get(slot)
    key = factor.tobytes()
    if entry is not None and entry[0] == key and kde._MATCH(samples.view("u1"), entry[1]):
        whitened = entry[2]
    else:
        if not np.isfinite(samples).all() or np.abs(samples).max() > 1e12:
            return None
        whitened = kde._SOLVE(factor, samples, lower=True).T
        if not kde._array(whitened, (n, 2), (16, 8)):
            return None
        if n <= 65536:
            if len(cache) == 4:
                del cache[next(iter(cache))]
            cache[slot] = (key, samples.tobytes(), whitened)
    # A matrix solve for queries could change LAPACK blocking and rounding.
    transpose = not factor.flags.f_contiguous
    matrix = factor.T if transpose else factor
    queries = np.empty((len(distances), 2))
    for j, pair in enumerate(distances):
        rhs = np.array([[pair[1]], [pair[0]]])
        point, info = _SOLVE(matrix, rhs, lower=not transpose, trans=transpose, unitdiag=False)
        if info:
            return None
        queries[j] = point[:, 0]
    result = _DENSITY(whitened, weights, queries, (factor[0, 0], factor[1, 1]), workers)
    if result is None:
        return None
    # The reference calls np.log on one binary64 element, even when many
    # other queries are waiting. A longer ufunc loop can select other code.
    for j in range(len(result)):
        result[j] = np.log(result[j : j + 1])[0]
    return result


def _batch(sampler, coords, workers, cache):
    if (
        type(coords) is not np.ndarray
        or coords.ndim != 2
        or coords.shape[1] != 2
        or not 1 <= len(coords) <= 1024
        or coords.dtype is not kde._TYPE
        or not coords.flags.c_contiguous
        or not coords.flags.aligned
        or not _live()
        or not np.isfinite(coords).all()
    ):
        return None
    profile = _chain(sampler)
    if profile is None:
        return None
    (low, high), knots, zs, kernels = profile
    mask = ((coords >= low) & (coords <= high)).all(axis=1)
    accepted = coords[mask]
    if not len(accepted):
        return None
    raw = _GRIDS(knots, accepted, zs, workers)
    if raw is None:
        return None
    records = raw.reshape(len(accepted), -1)
    values = records[:, len(knots) :].reshape(len(accepted), len(zs), 4)
    logs = np.empty((len(accepted), len(zs)))
    for i, kernel in enumerate(kernels):
        logp = _likelihood(kernel, values[:, i], workers, cache)
        if logp is None:
            return None
        logs[:, i] = logp
    scores = np.full(len(coords), -np.inf)
    total = np.zeros(len(accepted))
    for i in range(len(zs)):
        total += logs[:, i]
    scores[mask] = total
    trace = _TRACE.get()
    if trace is not None:
        trace(accepted, knots, records[:, : len(knots)], values, logs)
    # All rejection exits precede the first RNG mutation. Even zero-scatter
    # lens and source draws advance RandomState, including the normal cache.
    for _ in range(logs.size):
        _NORMAL(1, 0)
        _NORMAL(loc=1, scale=0)
    return scores, None


@contextmanager
def scope(workers):
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("workers must be an integer from 1 through 8")
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or _SAMPLER.compute_log_prob is not _ORIGINAL
        or not _standard()
    ):
        yield
        return
    try:
        pool = _native.LensWorkers(workers)
    except RuntimeError:
        yield
        return
    cache = {}
    owner = object()

    @wraps(_ORIGINAL)
    def compute(self, coords):
        if (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and _SAMPLER.compute_log_prob is compute
            and acceleration_enabled()
        ):
            result = _batch(self, coords, pool, cache)
            if result is not None:
                record_dispatch(_OP, "rust", "flat lens ensemble")
                return result
            record_dispatch(_OP, "emcee", "reference")
        return _ORIGINAL(self, coords)

    token = _ACTIVE.set(owner)
    try:
        _SAMPLER.compute_log_prob = compute
        yield
    finally:
        _ACTIVE.reset(token)
        cache.clear()
        pool = None
        if _SAMPLER.compute_log_prob is compute:
            _SAMPLER.compute_log_prob = _ORIGINAL
