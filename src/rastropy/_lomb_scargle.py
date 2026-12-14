"""Batch regular-grid Lomb-Scargle work behind the original Astropy classes."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.timeseries.periodograms.lombscargle.implementations import (
    fast_impl,
    fastchi2_impl,
    main,
    utils,
)

from . import _native
from ._config import acceleration_enabled, record_dispatch

_GRID = getattr(_native, "lomb_grid", None)
_PACK = getattr(_native, "lomb_systems", None)
_METHODS = main.METHODS
_CHI = fastchi2_impl.lombscargle_fastchi2
_SPREAD = utils.extirpolate
_TRIG = utils.trig_sum
_SOLVE = np.linalg.solve
_DOT = getattr(np, "vecdot", None)
_ACTIVE = ContextVar("rastropy_lomb_scargle", default=None)
_ERRORS = {"divide": "warn", "over": "warn", "invalid": "warn", "under": "ignore"}


def _vector(a):
    return (
        type(a) is np.ndarray
        and a.ndim == 1
        and a.dtype.metadata is None
        and a.flags.aligned
        and a.flags.c_contiguous
    )


def _spread(x, y, bins, order):
    if (
        type(bins) is not int
        or type(order) is not int
        or order != 4
        or not 4 <= bins <= 1 << 23
        or not _vector(x)
        or not _vector(y)
        or x.dtype != np.dtype("f8")
        or y.dtype not in (np.dtype("f8"), np.dtype("c16"))
        or not 256 <= len(x) <= 1 << 22
        or len(x) != len(y)
    ):
        return None
    raw = _GRID(x, y.view(np.float64), bins, y.dtype.kind == "c")
    return None if raw is None else raw.view(y.dtype)


def _eligible(args, options):
    if len(args) != 3 or options.keys() - {
        "normalization",
        "center_data",
        "fit_mean",
        "nterms",
        "use_fft",
        "trig_sum_kwds",
        "Nf",
        "f0",
        "df",
    }:
        return False
    if (
        not {"normalization", "center_data", "fit_mean", "nterms", "Nf", "f0", "df"}
        <= options.keys()
    ):
        return False
    t, y, dy = args
    freq = options["Nf"]
    k = options["nterms"]
    if (
        type(k) is not int
        or not 1 <= k <= 8
        or type(freq) is not int
        or not 256 <= freq <= 1 << 20
        or (6 * k + 2) * freq > 1 << 24
        or options.get("use_fft", True) is not True
        or options.get("trig_sum_kwds") is not None
        or type(options["center_data"]) is not bool
        or type(options["fit_mean"]) is not bool
        or type(options["normalization"]) is not str
        or options["normalization"] not in ("standard", "log", "model", "psd")
        or any(
            type(v) not in (float, np.float64) or not 0 < v <= 1e8
            for v in (options["f0"], options["df"])
        )
    ):
        return False
    if not _vector(t) or t.dtype != np.dtype("f8") or not 32 <= len(t) <= 1 << 22:
        return False
    for a in (t, y) if dy is None else (t, y, dy):
        if (
            not _vector(a)
            or len(a) != len(t)
            or a.dtype.kind != "f"
            or a.itemsize not in (4, 8)
            or not np.isfinite(a).all()
            or np.max(np.abs(a)) > 1e20
        ):
            return False
    return dy is None or np.min(dy) > 1e-15


def _power(t, y, dy, options):
    # Keep the reference summation and centering order, including integer
    # ones for omitted uncertainties and the original FFT approximation.
    terms = options["nterms"]
    bias = options["fit_mean"]
    count = options["Nf"]
    t, y, dy = np.broadcast_arrays(t, y, 1 if dy is None else dy)
    weights = dy**-2.0
    total = weights.sum()
    if bias or options["center_data"]:
        y = y - np.dot(weights, y) / total
    scaled = y / dy
    baseline = np.dot(scaled, scaled)
    if not (np.isfinite(baseline) and baseline > 0 and np.isfinite(total) and total > 0):
        return None
    sums = np.empty((6 * terms + 2, count))
    params = dict(df=options["df"], N=count, f0=options["f0"])
    for offset, harmonics, signal, dc in (
        (0, 2 * terms, weights, total),
        (4 * terms + 1, terms, weights * y, np.sum(y * weights)),
    ):
        sums[offset].fill(dc)
        for i in range(1, harmonics + 1):
            sine, cosine = _TRIG(t, signal, freq_factor=i, **params)
            sums[offset + 2 * i - 1] = sine
            sums[offset + 2 * i] = cosine
    if not np.isfinite(sums).all():
        return None

    # A singleton RHS axis asks NumPy 2.x to solve one system per bin.
    # Cap the temporary matrix memory independently of the grid length.
    width = 2 * terms + int(bias)
    batch = min(8192, (1 << 20) // (width * width))
    p = np.empty(count)
    for start in range(0, count, batch):
        end = min(start + batch, count)
        packed, values = _PACK(sums, terms, bias, start, end)
        rhs = values.reshape(-1, width)
        solution = _SOLVE(packed.reshape(-1, width, width), rhs[..., None])[..., 0]
        p[start:end] = _DOT(rhs, solution)
    if not np.isfinite(p).all():
        return None
    norm = options["normalization"]
    if norm == "psd":
        p *= 0.5
    elif norm == "standard":
        p /= baseline
    elif norm == "log":
        p = -np.log(1 - p / baseline)
    else:
        p /= baseline - p
    return p if np.isfinite(p).all() else None


@contextmanager
def scope():
    """Temporarily accelerate regular-grid searches in this main-thread context."""
    if (
        threading.current_thread() is not threading.main_thread()
        or _ACTIVE.get() is not None
        or not acceleration_enabled()
        or sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or sys.byteorder != "little"
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or any(f is None for f in (_PACK, _GRID, _DOT))
        or main.METHODS is not _METHODS
        or _METHODS.get("fastchi2") is not _CHI
        or utils.extirpolate is not _SPREAD
        or _SPREAD.__module__ != utils.__name__
        or _TRIG.__module__ != utils.__name__
        or _CHI.__module__ != fastchi2_impl.__name__
    ):
        yield
        return
    owner = object()

    def enabled():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and main.METHODS is _METHODS
            and _METHODS.get("fastchi2") is chi
            and utils.extirpolate is grid
            and utils.trig_sum is _TRIG
            and fast_impl.trig_sum is _TRIG
            and fastchi2_impl.trig_sum is _TRIG
            and fastchi2_impl.lombscargle_fastchi2 is _CHI
            and np.linalg.solve is _SOLVE
            and getattr(np, "vecdot", None) is _DOT
            and getattr(_native, "lomb_grid", None) is _GRID
            and getattr(_native, "lomb_systems", None) is _PACK
        )

    @wraps(_SPREAD)
    def grid(*args, **kwargs):
        if (
            len(args) == 4
            and not kwargs
            and enabled()
            and sys._getframe(1).f_code is _TRIG.__code__
            # The admitted batch temporarily raises on floating failures
            # so that it can replay the original warning or singular solve.
            and (np.geterr() == _ERRORS or sys._getframe(2).f_code is _power.__code__)
        ):
            result = _spread(*args)
            if result is not None:
                record_dispatch("timeseries.LombScargle.grid", "rust", "four-point")
                return result
        return _SPREAD(*args, **kwargs)

    @wraps(_CHI)
    def chi(*args, **kwargs):
        if enabled() and np.geterr() == _ERRORS and _eligible(args, kwargs):
            try:
                with np.errstate(divide="raise", over="raise", invalid="raise"):
                    result = _power(*args, kwargs)
            except (np.linalg.LinAlgError, FloatingPointError):
                result = None
            if result is not None:
                record_dispatch("timeseries.LombScargle.fastchi2", "rust", "normal equations")
                return result
        return _CHI(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        utils.extirpolate = grid
        _METHODS["fastchi2"] = chi
        yield
    finally:
        _ACTIVE.reset(token)
        if _METHODS.get("fastchi2") is chi:
            _METHODS["fastchi2"] = _CHI
        if utils.extirpolate is grid:
            utils.extirpolate = _SPREAD
