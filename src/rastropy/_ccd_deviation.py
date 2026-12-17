"""Specialize only the numeric block in CCDProc 2.5.1 create_deviation."""

import ast
import sys
from functools import lru_cache, wraps
from hashlib import sha256
from pathlib import Path
from types import CodeType, FunctionType

import ccdproc
import numpy as np
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty
from ccdproc import core, log_meta

from . import _native
from ._config import record_dispatch
from ._table_scope import _canonical, _source_descriptors

_LOG_SHA = "dfc2960a6250a95b56e6c13f220490ad138a6bf41c44333985e8b2844398f772"
_KERNEL = getattr(_native, "ccd_deviation", None)
_ERR = dict(divide="warn", over="warn", under="ignore", invalid="warn")


def _noise(frame, gain, readnoise, discard):
    # The original scalar conversion and unit checks have already run.
    if (
        not (2**-32 <= gain < 2**32)
        or not (readnoise == 0 or 2**-32 <= abs(readnoise) < 2**32)
        or np.geterr() != _ERR
        or getattr(_native, "ccd_deviation", None) is not _KERNEL
    ):
        return None
    a = frame.data
    if (
        type(a) is not np.ndarray
        or a.ndim != 2
        or not 4096 <= a.size <= 16_777_216
        or a.dtype != np.float64
        or a.dtype.metadata is not None
        or not a.flags.c_contiguous
        or not a.flags.aligned
    ):
        return None
    return _KERNEL(a, gain, readnoise**2, discard)


@lru_cache(maxsize=1)
def _numeric_branch(source, filename):
    # Only the exact, digest-checked CCDProc function is compiled. Keep the
    # original logging statement (including path, function and line) and the
    # original CCD copy, uncertainty setter and return. No module execution.
    body = ast.parse(source, filename=filename).body
    fn = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == "create_deviation")
    fn.decorator_list = []
    statements = {n.lineno: n for n in fn.body}
    start = fn.body.index(statements[371])
    notice = statements[373].orelse[-1]
    probe = ast.parse("var = _noise(ccd_data, gain_value, readnoise_value, disregard_nan)").body[0]
    condition = ast.parse("if var is None: pass").body[0]
    announce = ast.parse("if not disregard_nan: pass").body[0]
    for node in (probe, condition, announce):
        ast.increment_lineno(node, 370)
    # If the native arithmetic declines, use the entire original numeric
    # branch. This retains NumPy warnings, failures and the copy sequence.
    condition.body = fn.body[start:]
    announce.body = [notice]
    fn.body[start:] = [
        probe,
        condition,
        announce,
        statements[383],
        statements[385],
        statements[386],
    ]
    code = compile(ast.Module(body=[fn], type_ignores=[]), filename, "exec", dont_inherit=True)
    return next(c for c in code.co_consts if isinstance(c, CodeType))


def bindings(scope, active, source):
    original = core.create_deviation
    inner = getattr(original, "__wrapped__", None)
    if (
        _KERNEL is None
        or sys.version_info[:2] != (3, 12)
        or sys.flags.optimize
        or type(original) is not FunctionType
        or type(inner) is not FunctionType
        or ccdproc.create_deviation is not original
        or core.log_to_metadata is not log_meta.log_to_metadata
        or original.__globals__ is not vars(log_meta)
        or inner.__globals__ is not vars(core)
        or inner.__name__ != "create_deviation"
    ):
        return ()
    log_source = Path(log_meta.__file__).read_bytes()
    if sha256(log_source).hexdigest() != _LOG_SHA:
        return ()
    codes, _ = _source_descriptors(log_meta.__file__, log_source)
    outer_code = original.__code__
    if outer_code != codes.get(("wrapper", outer_code.co_firstlineno)):
        return ()
    try:
        _canonical(inner, {})
        _canonical(core.log_to_metadata, {})
    except RuntimeError:
        return ()
    closure = dict(zip(outer_code.co_freevars, original.__closure__, strict=True))
    if closure["func"].cell_contents is not inner:
        return ()
    code = _numeric_branch(source, core.__file__)
    defaults = inner.__defaults__
    old_code = inner.__code__

    def calculate(*args):
        result = _noise(*args)
        if result is not None:
            scope.deviations += 1
            record_dispatch("ccdproc.create_deviation", "rust", "detector noise")
        return result

    namespace = {**vars(core), "_noise": calculate}
    specialized = core.log_to_metadata(FunctionType(code, namespace, inner.__name__, defaults))

    @wraps(original)
    def wrapper(*args, **kwargs):
        frame = args[0] if args else kwargs.get("ccd_data")
        gain = args[1] if len(args) > 1 else kwargs.get("gain")
        noise = args[2] if len(args) > 2 else kwargs.get("readnoise")
        discard = args[3] if len(args) > 3 else kwargs.get("disregard_nan", False)
        if (
            not active()
            or core.create_deviation is not wrapper
            or ccdproc.create_deviation is not wrapper
            or original.__code__ is not outer_code
            or inner.__code__ is not old_code
            or inner.__defaults__ is not defaults
            or original.__wrapped__ is not inner
            or closure["func"].cell_contents is not inner
            or core.CCDData is not CCDData
            or core.StdDevUncertainty is not StdDevUncertainty
            or core.Quantity is not u.Quantity
            or core.u is not u
            or core.np is not np
            or core.logging is not namespace["logging"]
            or type(frame) is not CCDData
            or type(discard) is not bool
            or type(noise) is not u.Quantity
            or not noise.isscalar
            or (gain is not None and (type(gain) is not u.Quantity or not gain.isscalar))
        ):
            return original(*args, **kwargs)
        return specialized(*args, **kwargs)

    return (
        (core, "create_deviation", wrapper, original),
        (ccdproc, "create_deviation", wrapper, original),
    )
