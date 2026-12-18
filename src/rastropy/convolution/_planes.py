"""One scoped kernel spectrum and weight plane for Astropy's default FFT algorithm."""

import hashlib
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from importlib import import_module
from inspect import signature
from pathlib import Path

import astropy
import numpy as np
from astropy import convolution as ac

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = ac.convolve_fft
_PARAMS = signature(_ORIGINAL)
_SOURCE = import_module("astropy.convolution.convolve")
_SHA = "66daa07c9660815998ed83f9d1d38c688426c7a42cc2d8648be55fbc100fed76"
_ACTIVE = ContextVar("fft_kernel_owner", default=None)
_OP = "convolution.convolve_fft"
_ERRORS = dict(divide="warn", over="warn", invalid="warn", under="ignore")
_FFT = _PARAMS.parameters["fftn"].default
_IFFT = _PARAMS.parameters["ifftn"].default
_PLANE = getattr(_native, "fft_plane", None)
_LIMIT = 1 << 22
_MIN = 10 * np.finfo(complex).eps
_BINDINGS = (
    (ac, "convolve_fft", _ORIGINAL),
    (_SOURCE, "convolve_fft", _ORIGINAL),
    (_SOURCE, "_copy_input_if_needed", _SOURCE._copy_input_if_needed),
    (_SOURCE, "_next_fast_lengths", _SOURCE._next_fast_lengths),
    (np.fft, "fftn", _FFT),
    (np.fft, "ifftn", _IFFT),
    (np.fft, "ifftshift", np.fft.ifftshift),
    (_native, "fft_plane", _PLANE),
)


def _ready():
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _PLANE is None
        or _ORIGINAL.__module__ != _SOURCE.__name__
        or not _native.short_stack_fp_supported()
    ):
        return False
    try:
        return hashlib.sha256(Path(_SOURCE.__file__).read_bytes()).hexdigest() == _SHA
    except (OSError, TypeError):
        return False


def _eligible(args, kwargs):
    try:
        options = _PARAMS.bind(*args, **kwargs).arguments
    except TypeError:
        return None
    image = options.pop("array")
    kernel = options.pop("kernel")
    if type(kernel) is ac.Gaussian2DKernel:
        kernel = kernel.array
    for a in (image, kernel):
        if (
            type(a) is not np.ndarray
            or a.ndim != 2
            or a.size == 0
            or not a.flags.c_contiguous
            or a.dtype.kind != "f"
            or a.dtype.itemsize not in (4, 8)
            or a.dtype.metadata is not None
        ):
            return None
    if kernel.size > 262144 or image.size > _LIMIT:
        return None
    mask = options.pop("mask", None)
    if mask is not None and (
        type(mask) is not np.ndarray
        or mask.dtype != np.dtype(bool)
        or mask.shape != image.shape
        or not mask.flags.c_contiguous
    ):
        return None
    crop = options.pop("crop", True)
    preserve = options.pop("preserve_nan", False)
    if type(crop) is not bool or type(preserve) is not bool:
        return None
    for name, value in options.items():
        default = _PARAMS.parameters[name].default
        if value is default:
            continue
        if type(default) is str and type(value) is str and default == value:
            continue
        return None
    # An exact snapshot, including the sign of zero. No object identity shortcut.
    key = image.shape, kernel.shape, kernel.dtype.str, kernel.tobytes()
    return image, kernel, mask, crop, preserve, key


def _center(shape, padded):
    return tuple(slice(p // 2 - n // 2, p // 2 - n // 2 + n) for n, p in zip(shape, padded))


def _prepare(image, kernel, key, args, kwargs):
    # Stay within Astropy's own normalization and size checks. Do not retain a
    # kernel that can emit numeric warnings when transformed again.
    shape = tuple(int(x) for x in _SOURCE._next_fast_lengths(np.add(image.shape, kernel.shape)))
    if (
        shape[0] * shape[1] > _LIMIT
        or not np.isfinite(kernel).all()
        or kernel.min() < 0
        or kernel.max() > 1e6
    ):
        return _ORIGINAL(*args, **kwargs), None
    region = _center(image.shape, shape)
    spectrum = weights = missing = None
    count = 0

    def forward(a):
        nonlocal count, spectrum, weights, missing
        count += 1
        if count == 3:
            # Astropy writes the real inverse-transformed weights into this
            # very array after the FFT. The exterior stays one.
            missing = (a.real[region] == 0).tobytes()
            weights = a
        result = _FFT(a)
        if count == 2:
            spectrum = result
        return result

    # No positional fftn argument can be replaced by a keyword.
    result = _ORIGINAL(*args, **{**kwargs, "fftn": forward})
    if count != 3 or weights.shape != shape or spectrum.shape != shape:
        return result, None
    empty = weights < _MIN
    return result, (key, region, spectrum, weights, missing, empty if empty.any() else None)


def _apply(record, image, mask, crop, preserve):
    _, region, spectrum, weights, missing, empty = record
    padded = _PLANE(
        image.view("u1"),
        image.shape,
        spectrum.shape,
        image.dtype.str[0] == ">",
        missing,
        None if mask is None else mask.view("u1"),
    )
    if padded is None:
        return None
    # Keep the same NumPy complex operations, their order and the entire padded
    # result, including the imaginary component reachable through result.base.
    product = _FFT(padded) * spectrum
    if np.isnan(product).any():
        raise ValueError("Encountered NaNs in convolve.  This is disallowed.")
    product *= 1
    with np.errstate(divide="ignore", invalid="ignore"):
        out = _IFFT(product) / weights
    if empty is not None:
        out[empty] = 0.0
    if preserve:
        out[region][np.frombuffer(missing, dtype=bool).reshape(image.shape)] = np.nan
    return out[region].real if crop else out.real


@contextmanager
def scope():
    public = import_module("rastropy.convolution")
    deep = import_module("rastropy.convolution.convolve")
    if (
        threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or not _ready()
        or public.convolve_fft is not _ORIGINAL
        or deep.convolve_fft is not _ORIGINAL
    ):
        yield public.convolve_fft
        return
    owner = object()
    record = None

    @wraps(_ORIGINAL)
    def convolve_fft(*args, **kwargs):
        nonlocal record
        if (
            _ACTIVE.get() is owner
            and acceleration_enabled()
            and threading.current_thread() is threading.main_thread()
            and _native.short_stack_fp_supported()
            and len(args) <= 15
            and np.geterr() == _ERRORS
            and np.geterrcall() is None
            and sys.gettrace() is None
            and sys.getprofile() is None
            and all(getattr(obj, key, None) is func for obj, key, func in _BINDINGS)
        ):
            eligible = _eligible(args, kwargs)
            if eligible is not None:
                image, kernel, mask, crop, preserve, key = eligible
                if record is not None and record[0] == key:
                    result = _apply(record, image, mask, crop, preserve)
                    if result is not None:
                        record_dispatch(_OP, "rust", "reused spectrum and weights")
                        return result
                result, record = _prepare(image, kernel, key, args, kwargs)
                record_dispatch(_OP, "astropy", "prepare" if record is not None else "reference")
                return result
        return _ORIGINAL(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        public.convolve_fft = deep.convolve_fft = convolve_fft
        yield convolve_fft
    finally:
        record = None
        _ACTIVE.reset(token)
        # A copied Context may still hold the token from inside the scope.
        owner = object()
        for module in (public, deep):
            if module.convolve_fft is convolve_fft:
                module.convolve_fft = _ORIGINAL
