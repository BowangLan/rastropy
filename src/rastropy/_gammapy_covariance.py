"""Scoped covariance block arithmetic for fixed, Ray-free Gammapy installations."""

import hashlib
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from importlib.util import find_spec
from pathlib import Path
from types import FunctionType

import gammapy
import numpy as np
from gammapy.modeling import Parameter, Parameters, covariance
from gammapy.modeling.covariance import Covariance
from gammapy.utils import parallel

from . import _native
from ._config import acceleration_enabled, record_dispatch

_GET = Covariance.get_subcovariance
_SET = Covariance.set_subcovariance
_RAY = parallel.is_ray_initialized
_EXTRACT = getattr(_native, "covariance_extract", None)
_UPDATE = getattr(_native, "covariance_update", None)
_ACTIVE = ContextVar("gammapy_covariance", default=None)
_DTYPE = np.dtype("f8")
_ERRORS = dict(divide="warn", over="warn", invalid="warn", under="ignore")
_FILES = {
    "modeling/covariance.py": "4a3234267fdce02944392c4d6e920460c75c2f720665422e2d3d0d5cf29ed2b5",
    "modeling/parameter.py": "498cc5da3300870e5376c3a10e7b25f32d0e409ea19f7293ffb3428c92734d0c",
    "utils/parallel.py": "ae89a3da574565849eac2d59c45deba69994e3af036f6d77bfeba8292244b28b",
}
_BINDINGS = (
    (covariance, "is_ray_initialized", _RAY),
    (parallel, "is_ray_initialized", _RAY),
    (Covariance, "data", Covariance.data),
    (Covariance, "__init__", Covariance.__init__),
    (Parameters, "index", Parameters.index),
    (Parameters, "__getitem__", Parameters.__getitem__),
    (np, "ix_", np.ix_),
    (np, "allclose", np.allclose),
    (np, "diag", np.diag),
    (_native, "covariance_extract", _EXTRACT),
    (_native, "covariance_update", _UPDATE),
)


def _profile():
    if (
        gammapy.__version__ != "2.2"
        or np.__version__ != "2.5.5"
        or _UPDATE is None
        or _EXTRACT is None
        or "ray" in sys.modules
        or any(type(p) is not str for p in sys.path)
        or not _native.short_stack_fp_supported()
        or any(
            type(f) is not FunctionType
            or f.__globals__ is not vars(module)
            or f.__code__.co_qualname != name
            for f, module, name in (
                (_GET, covariance, "Covariance.get_subcovariance"),
                (_SET, covariance, "Covariance.set_subcovariance"),
                (_RAY, parallel, "is_ray_initialized"),
            )
        )
    ):
        return False
    try:
        root = Path(gammapy.__file__).parent
        return find_spec("ray") is None and all(
            hashlib.sha256((root / path).read_bytes()).hexdigest() == expected
            for path, expected in _FILES.items()
        )
    except (ImportError, OSError, TypeError, ValueError):
        return False


def _parameters(value):
    if type(value) is Parameters and "index" not in vars(value):
        pars = vars(value).get("_parameters")
        if (
            type(pars) is list
            and 1 <= len(pars) <= 1024
            and all(type(x) is Parameter for x in pars)
        ):
            return pars
    return None


def _indices(parent, selected):
    pars = _parameters(vars(parent).get("parameters"))
    sub = _parameters(selected)
    if pars is None or sub is None or len(sub) > len(pars):
        return None
    # Preserve the first occurrence in a parent with linked parameters.
    try:
        return [pars.index(p) for p in sub]
    except ValueError:
        return None


def _matrix(obj):
    state = vars(obj)
    if "_data" not in state:
        return None
    if state["_data"] is None:
        v = state.get("_variance")
        if type(v) is not np.ndarray or v.ndim != 1 or v.dtype is not _DTYPE:
            return None
    # Gammapy materializes a lazy diagonal on first access. Retain that effect.
    a = obj.data
    if (
        type(a) is np.ndarray
        and a.dtype is _DTYPE
        and a.flags.c_contiguous
        and a.flags.aligned
        and a.shape == (len(obj.parameters),) * 2
    ):
        return a
    return None


@contextmanager
def scope(*, shared_model=False):
    if (
        threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or Covariance.get_subcovariance is not _GET
        or Covariance.set_subcovariance is not _SET
        or not _profile()
    ):
        yield
        return

    path = tuple(sys.path)
    finders = tuple(sys.meta_path)
    owner = object()

    def active():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and "ray" not in sys.modules
            and tuple(sys.path) == path
            and tuple(sys.meta_path) == finders
            and sys.gettrace() is None
            and sys.getprofile() is None
            and Covariance.get_subcovariance is get
            and Covariance.set_subcovariance is put
            and all(getattr(obj, key, None) is f for obj, key, f in _BINDINGS)
        )

    @wraps(_GET)
    def get(*args, **kwargs):
        if len(args) == 2 and not kwargs and type(args[0]) is Covariance and active():
            parent, selected = args
            idx = _indices(parent, selected)
            if idx is not None:
                matrix = _matrix(parent)
                if matrix is not None:
                    result = _EXTRACT(matrix, idx)
                    if result is not None:
                        record_dispatch("gammapy.Covariance.get_subcovariance", "rust")
                        return Covariance(parameters=selected, data=result)
        return _GET(*args, **kwargs)

    @wraps(_SET)
    def put(*args, **kwargs):
        if (
            len(args) == 2
            and not kwargs
            and type(args[0]) is Covariance
            and type(args[1]) is Covariance
            and active()
            and np.geterr() == _ERRORS
            and np.geterrcall() is None
        ):
            parent, child = args
            idx = _indices(parent, vars(child).get("parameters"))
            if idx is not None:
                matrix = _matrix(parent)
                if matrix is not None and matrix.flags.writeable:
                    block = _matrix(child)
                    if block is not None and _UPDATE(matrix, block, idx):
                        record_dispatch("gammapy.Covariance.set_subcovariance", "rust")
                        return None
        return _SET(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        Covariance.get_subcovariance = get
        Covariance.set_subcovariance = put
        if shared_model:
            from . import _gammapy_models

            with _gammapy_models.scope(active):
                yield
        else:
            yield
    finally:
        _ACTIVE.reset(token)
        if Covariance.get_subcovariance is get:
            Covariance.get_subcovariance = _GET
        if Covariance.set_subcovariance is put:
            Covariance.set_subcovariance = _SET
