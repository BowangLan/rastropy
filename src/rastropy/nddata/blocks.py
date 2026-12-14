"""Block operations with Astropy's own NDData unpacking and validation."""

import math as _math
import sys as _sys
import threading as _threading
from contextlib import contextmanager as _contextmanager
from contextvars import ContextVar as _ContextVar
from functools import wraps as _wraps

import astropy as _astropy
import numpy as _np
from astropy import nddata as _nd
from astropy.nddata import blocks as _ref
from astropy.nddata.blocks import reshape_as_blocks as reshape_as_blocks

from rastropy import _native
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

__all__ = list(_ref.__all__)
_REDUCE = _ref.block_reduce
_REPEAT = _ref.block_replicate
_SUM = _np.sum
_MEAN = _np.mean
_REDUCERS = (_SUM, _MEAN, _np.nansum, _np.nanmean, _np.any, _np.all)
_NORMALIZE = _ref._process_block_inputs
_SUM_KERNEL = getattr(_native, "block_sum", None)
_COPY_KERNEL = getattr(_native, "block_expand", None)
_LIMIT = 1 << 28
_ACTIVE = _ContextVar("rastropy_blocks", default=None)
_BINDINGS = tuple(
    (name, getattr(_np, name))
    for name in (
        "sum",
        "mean",
        "repeat",
        "prod",
        "zeros",
        "array",
        "mod",
        "divide",
        "ascontiguousarray",
        "asanyarray",
        "atleast_1d",
        "any",
        "all",
        "nanmean",
        "nansum",
        "isnan",
        "isfinite",
        "where",
    )
)
_INTS = (
    int,
    _np.int8,
    _np.uint8,
    _np.int16,
    _np.uint16,
    _np.int32,
    _np.uint32,
    _np.int64,
    _np.uint64,
)


def __getattr__(name):
    return getattr(_ref, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_ref)))


def _blocks(data, size, kernel):
    # Only inspect exact types. User-defined coercions and callbacks must run
    # just once in the original implementation, including on failure.
    if (
        type(data) is not _np.ndarray
        or not 1 <= data.ndim <= 3
        or not 0 < data.size <= _LIMIT
        or not data.flags.c_contiguous
        or not data.flags.aligned
        or data.dtype.metadata is not None
        or data.dtype.fields is not None
        or not _enabled()
        or kernel is None
        or getattr(_native, kernel.__name__, None) is not kernel
        or _astropy.__version__ != "7.2.4"
        or _np.__version__ != "2.5.5"
        or _ref._process_block_inputs is not _NORMALIZE
        or _ref.reshape_as_blocks is not reshape_as_blocks
        or any(getattr(_np, name, None) is not v for name, v in _BINDINGS)
        or _np.getbufsize() != 8192
        or _np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
    ):
        return None
    if type(size) in (tuple, list):
        if not 1 <= len(size) <= 3 or any(type(x) not in _INTS for x in size):
            return None
    elif type(size) is _np.ndarray:
        if size.ndim > 1 or size.dtype.kind not in "iu" or not 1 <= size.size <= 3:
            return None
    elif type(size) not in _INTS:
        return None
    _, factors = _NORMALIZE(data, size)
    result = tuple(int(v) for v in factors)
    if any(v <= 0 or v > _LIMIT for v in result) or _math.prod(result) > _LIMIT:
        return None
    return result


def _pad(shape):
    return (1,) * (3 - len(shape)) + shape


def _reduce(data, size, func):
    factors = _blocks(data, size, _SUM_KERNEL)
    if factors is None:
        return None
    dtype = data.dtype
    if dtype.type not in (*_INTS[1:], _np.bool_, _np.float32, _np.float64):
        return None
    n = _math.prod(factors)
    outshape = tuple(length // b for length, b in zip(data.shape, factors, strict=True))
    if not all(outshape):
        return None
    mean = func is _MEAN or func is _np.nanmean
    logical = func is _np.any or func is _np.all
    missing = dtype.kind == "f" and (func is _np.nanmean or func is _np.nansum)
    if logical or dtype.kind == "b":
        # Count nonzero values. This also canonicalizes nonzero bool bytes.
        data = (data != 0).view(_np.uint8)
        dtype = data.dtype
        acc = _np.int64
    elif dtype.kind == "f" and dtype.itemsize in (4, 8):
        acc = dtype.type
    elif dtype.kind in "iu" and dtype.itemsize in (1, 2, 4, 8):
        if mean and (dtype.itemsize == 8 or n > 2**20):
            # Wide integer means cast individual inputs before accumulation.
            acc = _np.float64
        else:
            acc = _np.int64 if dtype.kind == "i" else _np.uint64
    else:
        return None
    # NumPy's iterator places the trailing singleton before the middle
    # output axis when reducing multiple planes into a one-column cube.
    special = len(outshape) == 3 and outshape[2] == 1 and factors[0] > 1
    shape = data.shape
    floating = acc in (_np.float32, _np.float64)
    if floating:
        # Adjacent reduction dimensions coalesce if the entire fast axis
        # belongs to one block. Keep the original output shape separately.
        while len(shape) > 1 and factors[-1] == shape[-1]:
            shape = (*shape[:-2], shape[-2] * shape[-1])
            factors = (*factors[:-2], factors[-2] * factors[-1])
        # With a single, trimmed horizontal block NumPy can combine rows
        # into a buffered reduction with a different addition tree.
        if len(shape) > 1 and shape[-1] != factors[-1] and shape[-1] // factors[-1] == 1:
            return None
        if factors[-1] > 8192:
            return None
    if missing:
        discard = _np.isnan(data)
        data = _np.where(discard, dtype.type(0), data)
    source = _np.ascontiguousarray(data, dtype=acc if floating else dtype.type)

    def allocate(kind):
        if not special:
            return _np.zeros(outshape, dtype=kind)
        word = _np.dtype(kind).itemsize
        stride = outshape[1] * word
        a = _np.ndarray(outshape, dtype=kind, strides=(stride, word, stride))
        a.fill(0)
        return a

    out = allocate(acc)
    # Use the same modulo-2**64 arithmetic for signed and unsigned sums.
    target = out if floating else out.view(_np.uint64)
    if not _SUM_KERNEL(source.reshape(-1), target.reshape(-1), _pad(shape), _pad(factors)):
        return None
    if logical:
        result = allocate(_np.bool_)
        if func is _np.all:
            return _np.equal(out, n, out=result)
        return _np.not_equal(out, 0, out=result)
    if mean:
        if missing:
            counts = allocate(_np.int64)
            if not _SUM_KERNEL(
                (~discard).reshape(-1).view(_np.uint8),
                counts.reshape(-1).view(_np.uint64),
                _pad(shape),
                _pad(factors),
            ):
                return None
            if not counts.all():
                # Let NumPy issue the original empty-slice warning.
                return None
            return _np.divide(out, counts, out=out, casting="unsafe")
        if floating:
            _np.divide(out, _np.intp(n), out=out, casting="unsafe")
        else:
            return _np.divide(out, n, out=allocate(_np.float64), dtype=_np.float64)
    return out


def _expand(data, size, conserve):
    factors = _blocks(data, size, _COPY_KERNEL)
    if factors is None:
        return None
    if data.dtype.kind not in "biufc" or data.itemsize not in (1, 2, 4, 8, 16):
        return None
    n = _math.prod(factors)
    if data.size * n > _LIMIT or data.size * n * max(data.itemsize, 8) > 2**31:
        return None
    if conserve:
        if data.dtype.kind == "c" or (data.dtype.kind == "f" and data.itemsize not in (4, 8)):
            return None
        # Apply NumPy's true divide before replication. This preserves dtype
        # promotion while avoiding a second full-resolution image.
        if data.dtype.kind == "f" and not _np.isfinite(data).all():
            return None
        data = data / n
    shape = tuple(k * f for k, f in zip(data.shape, factors, strict=True))
    result = _np.zeros(shape, dtype=data.dtype)
    _COPY_KERNEL(
        data.reshape(-1).view(_np.uint8),
        result.reshape(-1).view(_np.uint8),
        _pad(data.shape),
        _pad(factors),
        data.itemsize,
    )
    return result


@_nd.support_nddata
def block_reduce(data, block_size, func=_SUM):
    out = _reduce(data, block_size, func) if any(func is f for f in _REDUCERS) else None
    if out is None:
        _record("nddata.block_reduce", "astropy", "reference reduction")
        return _REDUCE.__wrapped__(data, block_size, func)
    _record("nddata.block_reduce", "rust", func.__name__)
    return out


@_nd.support_nddata
def block_replicate(data, block_size, conserve_sum=True):
    out = (
        _expand(data, block_size, conserve_sum) if type(conserve_sum) in (bool, _np.bool_) else None
    )
    if out is None:
        _record("nddata.block_replicate", "astropy", "reference replication")
        return _REPEAT.__wrapped__(data, block_size, conserve_sum)
    _record("nddata.block_replicate", "rust", "flux" if conserve_sum else "copy")
    return out


block_reduce.__doc__ = _REDUCE.__doc__
block_replicate.__doc__ = _REPEAT.__doc__


def _dispatch(original, local, owner):
    @_wraps(original)
    def call(*args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and _threading.current_thread() is _threading.main_thread()
            and _enabled()
        ):
            return local(*args, **kwargs)
        return original(*args, **kwargs)

    return call


@_contextmanager
def _scope():
    if _threading.current_thread() is not _threading.main_thread() or not _enabled():
        yield
        return
    owner = object()
    changed = []
    token = None
    photo = _sys.modules.get("photutils.background.background_2d")
    try:
        for name, original, local in (
            ("block_reduce", _REDUCE, block_reduce),
            ("block_replicate", _REPEAT, block_replicate),
        ):
            call = _dispatch(original, local, owner)
            modules = (_ref, _nd, photo) if original is _REPEAT else (_ref, _nd)
            for mod in modules:
                if mod is not None and vars(mod).get(name) is original:
                    setattr(mod, name, call)
                    changed.append((mod, name, original, call))
        if changed:
            token = _ACTIVE.set(owner)
        yield
    finally:
        if token is not None:
            _ACTIVE.reset(token)
        for mod, name, original, call in reversed(changed):
            if vars(mod).get(name) is call:
                setattr(mod, name, original)
            if original is _REPEAT:
                photo = _sys.modules.get("photutils.background.background_2d")
                if photo is not None and vars(photo).get(name) is call:
                    setattr(photo, name, original)
