"""Guarded biweight reductions over groups and dense axes."""

import functools
import inspect
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from importlib import import_module
from types import FunctionType

import astropy
import numpy as np
from astropy import stats as _reference
from astropy.stats import funcs as _funcs

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_MODULE = import_module("astropy.stats.biweight")
_NAMES = ("biweight_location", "biweight_midvariance", "biweight_scale")
_KERNEL = getattr(_native, "segmented_biweight", None)
_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_REFS = {name: getattr(_MODULE, name) for name in _NAMES}
_DEFAULTS = {
    "biweight_location": (6.0, None, None),
    "biweight_midvariance": (9.0, None, None, False),
    "biweight_scale": (9.0, None, None, False),
}
_METHODS = tuple(
    (name, fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__, dict(fn.__kwdefaults__ or {}))
    for name in (*_NAMES, "_stat_functions", "median_absolute_deviation")
    for fn in (vars(_MODULE).get(name),)
    if type(fn) is FunctionType
    and fn.__code__.co_name == name
    and fn.__globals__ is vars(_funcs if name == "median_absolute_deviation" else _MODULE)
)
_NP = {
    k: getattr(np, k)
    for k in (
        "abs",
        "asanyarray",
        "median",
        "sum",
        "nanmedian",
        "nansum",
        "power",
        "sqrt",
        "expand_dims",
        "where",
        "ones",
        "ndim",
        "isnan",
    )
}
_ACTIVE = ContextVar("rastropy_biweight", default=None)


def _trusted(skip_nan, variance):
    if (
        not acceleration_enabled()
        or _KERNEL is None
        or getattr(_native, "segmented_biweight", None) is not _KERNEL
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or np.getbufsize() != 8192
        or np.geterr() != _ERRORS
        or not _native.short_stack_fp_supported()
        or len(_METHODS) != 5
        or _MODULE.np is not np
        or _funcs.np is not np
        or _MODULE.median_absolute_deviation is not _funcs.median_absolute_deviation
        or any(vars(np).get(k) is not v for k, v in _NP.items())
    ):
        return False
    # The tested NumPy AVX2 path uses scalar libm for exponent four. A
    # vector math implementation on another target can round differently.
    if variance and np._core._multiarray_umath.__cpu_features__.get("AVX512F", True):
        return False
    if skip_nan and (
        _funcs.HAS_BOTTLENECK
        or _MODULE.nanmedian is not np.nanmedian
        or _MODULE.nansum is not np.nansum
    ):
        return False
    for name, fn, code, defaults, kw, original in _METHODS:
        if name in _DEFAULTS and (
            type(defaults) is not tuple
            or len(defaults) != len(_DEFAULTS[name])
            or any(type(x) is not type(y) or x != y for x, y in zip(defaults, _DEFAULTS[name]))
            or type(kw) is not dict
            or tuple(kw) != ("ignore_nan",)
            or kw["ignore_nan"] is not False
        ):
            return False
        if (
            vars(_MODULE).get(name) is not fn
            or fn.__code__ is not code
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kw
            or (
                kw is not None
                and (
                    kw.keys() != original.keys() or any(kw[k] is not v for k, v in original.items())
                )
            )
        ):
            return False
    return True


def _bindings():
    owner = _ACTIVE.get()
    if owner is not None and owner[0] is threading.current_thread() and owner[1]:
        return owner[2]
    return _REFS


def operation(func, local):
    """Resolve only audited functions called with their unmodified defaults."""
    if type(func) is not FunctionType or "reduceat" in vars(func):
        return None
    bindings = _bindings()
    for name, original in _REFS.items():
        if vars(_reference).get(name) is not bindings[name]:
            return None
        if func is original or func is bindings[name]:
            return name if _trusted(False, name != "biweight_location") else None
    for name, fn, code, defaults, kw in local._GROUPED_BIWEIGHT_CALLBACKS:
        if (
            func is fn
            and vars(local).get(name) is fn
            and fn.__code__ is code
            and fn.__defaults__ is defaults
            and fn.__kwdefaults__ is kw
            and type(kw) is dict
            and tuple(kw) == ("ignore_nan",)
            and kw["ignore_nan"] is False
        ):
            return name if _trusted(False, name != "biweight_location") else None
    return None


def _values(data, skip_nan):
    dtype = data.dtype
    if (
        dtype.metadata is not None
        or data.size > 32_000_000
        or not (
            (dtype.kind == "f" and dtype.itemsize in (4, 8))
            or (dtype.kind in "iu" and dtype.itemsize <= 4)
        )
    ):
        return None
    if dtype.kind == "f" and (skip_nan or dtype.itemsize == 4):
        # A cast from float32 quiets a signaling NaN. Inspect its raw
        # exponent and quiet bit first to avoid consuming its warning.
        bits = data.view(dtype.str.replace("f", "u"))
        sign, inf, quiet = (
            (0x7FFF_FFFF, 0x7F80_0000, 0x7FC0_0000)
            if dtype.itemsize == 4
            else (0x7FFF_FFFF_FFFF_FFFF, 0x7FF0_0000_0000_0000, 0x7FF8_0000_0000_0000)
        )
        mag = bits & sign
        invalid = (mag >= inf) & (mag < quiet) if skip_nan else mag >= inf
        if np.any(invalid):
            return None
    return np.require(data, dtype=np.float64, requirements=["C", "A"]).reshape(-1)


def column(values, indices, name):
    values = _values(values, False)
    if values is None:
        return None
    out = _KERNEL(values, indices, "groups", name != "biweight_location", False, False)
    if out is not None and name == "biweight_scale":
        np.sqrt(out, out=out)
    # Column(list_of_scalars) owns its backing ndarray. A Rust Vec exposed
    # directly here would instead retain a foreign capsule in column.base.
    return None if out is None else out.copy()


def axis_result(name, data, c, M, axis, modify_sample_size=False, ignore_nan=False):
    variance = name != "biweight_location"
    if (
        type(data) is not np.ndarray
        or not 2 <= data.ndim <= 4
        or not data.flags.c_contiguous
        or not 256 <= data.size <= 32_000_000
        or type(c) not in (int, float)
        or c != (9.0 if variance else 6.0)
        or M is not None
        or type(ignore_nan) is not bool
        or type(modify_sample_size) is not bool
        or not _trusted(ignore_nan, variance)
    ):
        return None
    axes = (axis,) if type(axis) is int else axis
    if (
        type(axes) is not tuple
        or not 1 <= len(axes) < data.ndim
        or any(type(i) is not int or not -data.ndim <= i < data.ndim for i in axes)
    ):
        return None
    axes = tuple(i % data.ndim for i in axes)
    if axes == tuple(range(data.ndim - len(axes), data.ndim)):
        shape = data.shape[: -len(axes)]
        mode = "contiguous"
    elif len(axes) == 1:
        data = np.moveaxis(data, axes[0], -1)
        shape = data.shape[:-1]
        mode = "contiguous" if data.flags.c_contiguous else "strided"
    else:
        return None
    groups = 1
    for n in shape:
        groups *= n
    width = data.size // groups
    if not 2 <= groups <= 4_000_000 or not 1 <= width <= 4096:
        return None
    values = _values(data, ignore_nan)
    if values is None:
        return None
    indices = np.arange(0, data.size + 1, width, dtype=np.intp)
    out = _KERNEL(values, indices, mode, variance, modify_sample_size, ignore_nan)
    if out is None:
        return None
    # np.where creates an owning, writable result, even for a one-dimensional result.
    result = out.reshape(shape).copy()
    if name == "biweight_scale":
        np.sqrt(result, out=result)
    record_dispatch("stats." + name, "rust", "axis")
    return result


def _handler(name, original, owner):
    sig = inspect.signature(original)

    @functools.wraps(original)
    def bound(*args, **kwargs):
        if _ACTIVE.get() is owner and owner[0] is threading.current_thread() and owner[1]:
            try:
                arguments = sig.bind(*args, **kwargs)
            except TypeError:
                return original(*args, **kwargs)
            arguments.apply_defaults()
            if arguments.arguments.get("axis") is not None:
                out = axis_result(name, **arguments.arguments)
                if out is not None:
                    return out
        return original(*args, **kwargs)

    return bound


@contextmanager
def scope():
    """Accelerate top-level Astropy and already-imported Photutils bindings."""
    if (
        threading.current_thread() is not threading.main_thread()
        or _bindings() is not _REFS
        or not _trusted(False, False)
        or any(vars(_reference).get(k) is not v for k, v in _REFS.items())
    ):
        yield
        return
    aliases = {}
    owner = [threading.current_thread(), True, aliases]
    for name, fn in _REFS.items():
        aliases[name] = _handler(name, fn, owner)
    changed = []
    token = _ACTIVE.set(owner)
    try:
        for module in (_reference, sys.modules.get("photutils.background.core")):
            if module is None:
                continue
            for k, original in _REFS.items():
                if vars(module).get(k) is original:
                    setattr(module, k, aliases[k])
                    changed.append((module, k, original))
        yield
    finally:
        owner[1] = False
        for module, k, original in reversed(changed):
            if vars(module).get(k) is aliases[k]:
                setattr(module, k, original)
        _ACTIVE.reset(token)
