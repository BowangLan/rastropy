"""Whole-list CCDProc dispatch. This module is loaded only by the CCDProc scope."""

import functools
import inspect
from collections import OrderedDict
from pathlib import Path
from types import FunctionType

import astropy.stats as stats
import ccdproc
import numpy as np
from astropy import units as u
from astropy.io.fits import Card, Header
from astropy.nddata import CCDData, StdDevUncertainty
from ccdproc import combiner as mod

from . import _exposure, _sigma_axis
from ._config import record_dispatch
from ._table_scope import _canonical, _source_descriptors

_TYPES = (np.uint8, np.uint16, np.int16, np.int32, np.uint32, np.float32, np.float64)
_UNITS = (u.Unit, u.IrreducibleUnit, u.PrefixUnit, u.CompositeUnit)
_FIELDS = {"_data", "_mask", "_unit", "_uncertainty", "_wcs", "_psf", "_flags", "_meta"}
_SIMPLE = (str, int, float, bool, complex, type(None))


def _ordinary_meta(meta):
    # Avoid parsing lazy FITS values or calling user-defined deepcopy methods.
    if type(meta) is Header:
        return type(meta._cards) is list and all(
            type(card) is Card and type(card._value) in _SIMPLE for card in meta._cards
        )
    return type(meta) in (dict, OrderedDict) and all(
        type(k) is str and type(v) in _SIMPLE for k, v in meta.items()
    )


def _plane(x, shape, dtype):
    return (
        type(x) is np.ndarray
        and x.shape == shape
        and x.dtype.type is dtype
        and x.dtype.metadata is None
        and x.dtype.isnative
        and x.flags.aligned
        and x.strides[1] == x.itemsize
        and x.strides[0] >= shape[1] * x.itemsize
    )


def _inputs(images, memory):
    if (
        type(images) is not list
        or not 2 <= len(images) <= 64
        or any(type(obj) is not CCDData or vars(obj).keys() != _FIELDS for obj in images)
    ):
        return None
    first = images[0]
    x = first.data
    if (
        type(x) is not np.ndarray
        or x.ndim != 2
        or min(x.shape) < 2
        or x.dtype.type not in _TYPES
        or x.size < 1024
        or not 4096 <= x.size * len(images) <= 67_108_864
    ):
        return None
    extra = 0
    for obj in images:
        if (
            obj.wcs is not None
            or obj.psf is not None
            or obj.flags is not None
            or type(obj.unit) not in _UNITS
            or obj.unit != first.unit
            or not _plane(obj.data, x.shape, x.dtype.type)
            or not _ordinary_meta(obj.meta)
        ):
            return None
        if not obj.data.flags.c_contiguous:
            extra += obj.data.nbytes
        err = obj.uncertainty
        if err is not None and (
            type(err) is not StdDevUncertainty
            or not _plane(err.array, x.shape, np.float64)
            or err.unit != obj.unit
            or getattr(err, "_parent_nddata", None) is None
            or err.parent_nddata is not obj
        ):
            return None
        if obj.mask is not None:
            if not _plane(obj.mask, x.shape, np.bool_):
                return None
            if not obj.mask.flags.c_contiguous:
                extra += obj.mask.nbytes
    if extra > memory // 2:
        return None
    return (
        [np.ascontiguousarray(a.data) for a in images],
        [None if a.mask is None else np.ascontiguousarray(a.mask).view("u1") for a in images],
    )


def _try_combine(options):
    method, memory = options["method"], options["mem_limit"]
    if (
        type(method) is not str
        or method not in ("average", "median", "sum")
        or type(memory) not in (int, float)
        or not 1_000_000 <= memory <= 1e18
        or options["output_file"] is not None
        or options["weights"] is not None
        or options["scale"] is not None
        or options["clip_extrema"] is not False
        or options["minmax_clip"] is not False
        or options["combine_uncertainty_function"] is not None
        or options["ccdkwargs"]
        or (options["dtype"] is not None and options["dtype"] is not np.float64)
        or type(options["sigma_clip"]) is not bool
    ):
        return None
    clipping = None
    if options["sigma_clip"]:
        center = options["sigma_clip_func"]
        scale = options["sigma_clip_dev_func"]
        if _sigma_axis._kind(center, scale) is not None:
            center, scale = "mean", "std"
        elif (
            type(center) is not str
            or type(scale) is not str
            or center not in ("mean", "median")
            or scale not in ("std", "mad_std")
        ):
            return None
        lo, hi = options["sigma_clip_low_thresh"], options["sigma_clip_high_thresh"]
        if any(type(v) not in (float, int, np.float64, type(None)) for v in (lo, hi)):
            return None
        if not (1e-6 <= (lo or 3) <= 1e6 and 1e-6 <= (hi or 3) <= 1e6):
            return None
        clipping = (center, scale, lo or 3, hi or 3, 1)
    images = options["img_list"]
    inputs = _inputs(images, memory)
    if inputs is None:
        return None
    x = images[0].data
    # The float64 template has data, uncertainty and a boolean mask.
    factor = (3 if method == "median" else 2) * 1.3
    chunks = int((factor * (17 * x.size) * len(images)) / memory) + 1
    if chunks > 1:
        dx, dy = mod._calculate_step_sizes(*x.shape, chunks)
        if (x.shape[0] % dx or dx) * (x.shape[1] % dy or dy) == 1:
            return None  # NumPy can reduce a contiguous scalar lane pairwise.
    result = _exposure._FUSED(*inputs, method + "_ccd", 0, clipping)
    if result is None:
        return None
    out = images[0].copy()
    out.data = result[0]
    if out.uncertainty is None:
        out.uncertainty = StdDevUncertainty(result[1], copy=False)
    else:
        out.uncertainty.array[...] = result[1]
    if out.mask is None:
        out.mask = np.zeros(x.shape, dtype=bool)
    else:
        out.mask.fill(False)
    if chunks > 1:
        mod.log.info(
            f"splitting each image into {chunks} chunks to limit memory usage to {memory} bytes.",
            extra={"origin": mod.__name__},
        )
    return out


def bindings(scope, active):
    """Install the same wrapper on the public re-export and defining module."""
    original = mod.combine
    cls = mod.Combiner
    if type(original) is not FunctionType or ccdproc.combine is not original:
        return ()
    codes, _ = _source_descriptors(mod.__file__, Path(mod.__file__).read_bytes())
    if (
        original.__globals__ is not vars(mod)
        or original.__code__ != codes.get(("combine", original.__code__.co_firstlineno))
        or getattr(cls.__init__, "__globals__", None) is not vars(mod)
        or getattr(inspect.unwrap(cls.sigma_clipping), "__globals__", None) is not vars(mod)
        or mod.sigma_clip is not stats.sigma_clip
        or mod.sigma_func.__globals__["stats"].median_absolute_deviation
        is not stats.median_absolute_deviation
    ):
        return ()
    sources = {}
    for f in (cls.__init__, mod._calculate_step_sizes, mod._calculate_size_of_image):
        _canonical(f, sources)
    signature = inspect.signature(original)
    defaults = original.__defaults__
    code = original.__code__
    methods = (cls.average_combine, cls.median_combine, cls.sum_combine)
    expected = (
        (None, None, np.nanstd, np.nansum),
        (None, None, mod.sigma_func),
        (None, None, np.nanstd),
    )
    if any(
        f.__defaults__ is None
        or len(f.__defaults__) != len(want)
        or any(a is not b for a, b in zip(f.__defaults__, want, strict=True))
        for f, want in zip(methods, expected, strict=True)
    ):
        return ()
    originals = [(f, f.__code__, f.__defaults__) for f in methods]
    checks = [
        (obj, key, vars(obj)[key])
        for obj, names in (
            (
                cls,
                (
                    "__init__",
                    "sigma_clipping",
                    "scaling",
                    "weights",
                    "dtype",
                    "_combination_setup",
                    "_get_scaled_data",
                    "_get_nan_substituted_data",
                ),
            ),
            (
                mod,
                (
                    "_default_average",
                    "_default_median",
                    "_default_sum",
                    "sigma_func",
                    "sigma_clip",
                    "_calculate_step_sizes",
                    "_calculate_size_of_image",
                ),
            ),
            (stats, ("median_absolute_deviation", "sigma_clip")),
            (CCDData, ("copy", "data", "uncertainty")),
        )
        for key in names
    ]

    @functools.wraps(original)
    def wrapper(*args, **kwargs):
        if (
            active()
            and _exposure._runtime()
            and _exposure._can_fuse()
            and _exposure._reducers_unchanged()
            and mod.Combiner is cls is ccdproc.Combiner
            and not mod.HAS_BOTTLENECK
            and mod.CCDData is CCDData
            and mod.StdDevUncertainty is StdDevUncertainty
            and original.__defaults__ is defaults
            and original.__code__ is code
            and all(f.__code__ is c and f.__defaults__ is d for f, c, d in originals)
            and all(vars(obj).get(key) is value for obj, key, value in checks)
            and all(vars(obj).get(key) is value for obj, key, value, _ in scope._bindings)
        ):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                pass  # The original owns argument validation and error text.
            else:
                bound.apply_defaults()
                output = _try_combine(bound.arguments)
                if output is not None:
                    scope.fused += 1
                    scope.combinations += 1
                    scope.stacks += int(bound.arguments["sigma_clip"])
                    record_dispatch("ccdproc.combine", "rust", bound.arguments["method"])
                    return output
        return original(*args, **kwargs)

    return tuple((obj, "combine", wrapper, original) for obj in (mod, ccdproc))
