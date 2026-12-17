"""Guard Astropy's Decimal conversion for ordinary JD/MJD text."""

import decimal

import numpy as np
from astropy.time import utils

from rastropy import _native

_PARSE = getattr(_native, "julian_parse", None)
_RENDER = getattr(_native, "julian_render", None)
_CONTEXT = decimal.localcontext
_DECIMAL = decimal.Decimal
_GET = decimal.getcontext
_LIMIT = 1 << 24
_TO_DECIMAL = utils.twoval_to_decimal1
_VECTORS = {
    name: (getattr(utils, name), getattr(utils, name + "1"))
    for name in ("bytes_to_twoval", "decimal_to_twoval", "twoval_to_string", "twoval_to_bytes")
}


def _standard():
    ctx = _GET()
    if (
        utils.decimal is not decimal
        or decimal.Decimal is not _DECIMAL
        or decimal.localcontext is not _CONTEXT
        or decimal.getcontext is not _GET
        or utils._enough_decimal_places != 34
        or utils.twoval_to_decimal1 is not _TO_DECIMAL
        or ctx.rounding != decimal.ROUND_HALF_EVEN
        or ctx.Emin > -999
        or ctx.Emax < 999
        or ctx.clamp
        or ctx.traps[decimal.Inexact]
        or ctx.traps[decimal.Rounded]
        or ctx.traps[decimal.FloatOperation]
    ):
        return False
    for name, (vector, op) in _VECTORS.items():
        if (
            getattr(utils, name, None) is not vector
            or getattr(utils, name + "1", None) is not op
            or vector.pyfunc is not op
            or vector.otypes is not None
            or vector.signature is not None
            or vector.cache
            or vector.excluded != (set("fmt") if name.startswith("twoval_to") else set())
        ):
            return False
    return True


def parts(a, name, in_subfmt, out_subfmt):
    wide = a.dtype.kind == "U"
    if (
        _PARSE is None
        or getattr(_native, "julian_parse", None) is not _PARSE
        or in_subfmt not in ("*", "str" if wide else "bytes")
        or out_subfmt not in ("*", "str", "bytes", "float", "long", "decimal")
        or a.size > _LIMIT
        or not a.dtype.isnative
        or a.dtype.metadata is not None
        or not 1 <= a.itemsize <= (128 if wide else 32)
        or not a.flags.c_contiguous
        or not a.flags.aligned
        or not _standard()
    ):
        return None
    return _PARSE(a.view("u1").reshape(*a.shape, a.itemsize), wide, name == "mjd")


def render(a, b, name, subfmt):
    if (
        _RENDER is None
        or getattr(_native, "julian_render", None) is not _RENDER
        or a.size > _LIMIT
        or not _standard()
    ):
        return None
    wide = subfmt == "str"
    result = _RENDER(a, b, wide, name == "mjd")
    if result is None:
        return None
    data, used = result
    # np.vectorize returns a writable owner of the narrowest common dtype.
    dtype = np.dtype(f"{'U' if wide else 'S'}{used}")
    return data[:, :used].view(dtype).reshape(a.shape).copy()
