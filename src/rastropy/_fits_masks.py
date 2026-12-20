"""Provide Astropy's FITS reader with NaN tests for one private record array."""

import sys
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import numpy as np
from astropy.io.fits import column, connect, fitsrec

from . import _fits_getval as common
from . import _fits_valid as valid
from . import _native

_KERNEL = getattr(_native, "fits_numeric_masks", None)
_READER = valid._READER
_UNPACK = np.unpackbits
_ARRAY = np.ndarray
_ISNAN = np.isnan
_SOURCES = (
    (connect, "12197ea2feafb9213bfeca9e40795d260ada1f3094f4025a69adaeb28d838eeb"),
    (fitsrec, "5cdfc3fc9711ac8450a42179ba9038ee80d4b906ccb76dc2e1947191cdfaf5ee"),
    (column, "6358b03428a0857d8bd9a0e502657c46bde97fe88684652e3bbcf69908c58c68"),
)


def _live():
    return (
        common._SUPPORTED
        and valid._ready()
        and valid._READER is _READER
        and _READER.__globals__ is vars(connect)
        and _READER.__module__ == connect.__name__
        and _READER.__name__ == "read_table_fits"
        and _READER.__code__.co_filename == connect.__file__
        and _READER.__closure__ is None
        and _READER.__kwdefaults__ is None
        and not hasattr(_READER, "__wrapped__")
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "fits_numeric_masks"
        and getattr(_native, "fits_numeric_masks", None) is _KERNEL
        and np.unpackbits is _UNPACK
        and np.ndarray is _ARRAY
        and np.isnan is _ISNAN
        and type(_ISNAN) is np.ufunc
        and sys.gettrace() is None
        and sys.getprofile() is None
    )


def supported():
    if not _live():
        return False
    try:
        return all(sha256(Path(m.__file__).read_bytes()).hexdigest() == h for m, h in _SOURCES)
    except (OSError, TypeError):
        return False


class _NumericTests:
    """Override only the reader's local np.isnan call, for the exact original field view."""

    def __init__(self, fields):
        self.fields = fields

    def __getattr__(self, key):
        return getattr(np, key)

    def isnan(self, array):
        if type(array) is _ARRAY:
            plan = self.fields.get(array.ctypes.data)
            if plan is not None:
                dtype, shape, strides, bits = plan
                if array.dtype == dtype and array.shape == shape and array.strides == strides:
                    if bits is None:
                        # The only consumer is np.any. A false result takes
                        # the unmasked Column branch without retaining a mask.
                        return False
                    mask = _UNPACK(bits, count=array.size)
                    return mask.reshape(shape).astype(bool)
        return _ISNAN(array)


def reader(data):
    if not _live():
        return None
    layout = valid._layout(data, numeric=True)
    if layout is None:
        return None
    fields = []
    specs = []
    for col, (width, component) in zip(data.columns, layout, strict=True):
        if component not in (4, 8):
            continue
        dtype, offset = data.dtype.fields[col.name][:2]
        fields.append((offset, width, component, dtype.base.kind == "c"))
        shape = (len(data), *dtype.shape)
        strides = (data.itemsize, dtype.base.itemsize) if dtype.shape else (data.itemsize,)
        specs.append((offset, dtype.base, shape, strides))
    if not fields:
        return None
    raw = data.view(np.ndarray).view(np.uint8)
    masks = _KERNEL(raw, data.itemsize, fields)
    if masks is None:
        return None
    start = raw.ctypes.data
    tests = {
        start + off: (dtype, shape, strides, bits)
        for (off, dtype, shape, strides), bits in zip(specs, masks, strict=True)
    }
    # Execute the installed reader with a private globals dictionary. Avoid
    # replacing np.isnan globally, including during calls to user code.
    namespace = dict(vars(connect), np=_NumericTests(tests))
    return FunctionType(_READER.__code__, namespace, _READER.__name__, _READER.__defaults__)
