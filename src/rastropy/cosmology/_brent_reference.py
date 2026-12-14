"""Private source and live-binding admission for the audited Brent reference.

The source audit happens once. Installed dependency files and ordinary module
objects are assumed to remain immutable; the callable roles, code objects, and
defaults used by the reference solver are checked again on every admission.
This does not audit every transitive NumPy, unit, or cosmology implementation.
"""

import hashlib
import importlib
import sys
import types
from pathlib import Path

import astropy
import astropy.cosmology as _cosmology
import numpy as np
import scipy
import scipy.optimize as _public_optimize
from astropy.cosmology import z_at_value as reference_z_at_value

__all__ = []

_ASTROPY_OPTIMIZE = importlib.import_module("astropy.cosmology._src.funcs.optimize")
_MINIMIZE = importlib.import_module("scipy.optimize._minimize")
_OPTIMIZE = importlib.import_module("scipy.optimize._optimize")
_BRENT = vars(_OPTIMIZE).get("Brent")
_REFERENCE = reference_z_at_value
_BRENT_ATTRIBUTES = frozenset(
    {
        "__module__",
        "__init__",
        "set_bracket",
        "get_bracket_info",
        "optimize",
        "get_result",
        "__dict__",
        "__weakref__",
        "__doc__",
    }
)
_MODULES = (
    ("astropy", astropy),
    ("astropy.cosmology", _cosmology),
    ("astropy.cosmology._src.funcs.optimize", _ASTROPY_OPTIMIZE),
    ("numpy", np),
    ("scipy", scipy),
    ("scipy.optimize", _public_optimize),
    ("scipy.optimize._minimize", _MINIMIZE),
    ("scipy.optimize._optimize", _OPTIMIZE),
)
_SOURCE_SHA256 = {
    "astropy.cosmology._src.funcs.optimize": (
        "8fcdcbdea699fb499acc072f03fa36c323442e722317e1c99e74b86c65d7f9de"
    ),
    "scipy.optimize._optimize": (
        "f5ad5bc0ec01d9f0adafad622631a59ab8efc90019f41efbbef19c8b2feaf430"
    ),
    "scipy.optimize._minimize": (
        "6b20ec664e77e2f8f7d725eba541c3765ca9037e9d759b18627da9bdf8933ca6"
    ),
}


def _runtime_ready():
    return (
        sys.implementation.name == "cpython"
        and sys.version_info[:3] == (3, 12, 16)
        and sys.platform == "linux"
        and sys.byteorder == "little"
        and vars(astropy).get("__version__") == "7.2.4"
        and vars(np).get("__version__") == "2.5.5"
        and vars(scipy).get("__version__") == "1.18.1"
        and all(sys.modules.get(name) is module for name, module in _MODULES)
    )


def _codes(code):
    yield code
    for value in code.co_consts:
        if type(value) is types.CodeType:
            yield from _codes(value)


def _literal_equal(actual, expected):
    """Compare only the immutable literal defaults present in these sources."""
    if type(actual) is not type(expected):
        return False
    if type(expected) is tuple:
        return len(actual) == len(expected) and all(
            _literal_equal(a, b) for a, b in zip(actual, expected)
        )
    return actual == expected


def _keywords_equal(actual, expected):
    if expected is None:
        return actual is None
    return (
        type(actual) is dict
        and all(type(key) is str for key in actual)
        and actual.keys() == expected.keys()
        and all(_literal_equal(actual[key], value) for key, value in expected.items())
    )


def _specifications():
    # owner, binding name, defining module, compiled qualname, literal defaults,
    # and literal keyword defaults. Aliased public/private bindings are separate
    # roles so either side being replaced makes admission fail.
    scalar_defaults = (1e-8, 1000, 1e-8, 500, "Brent", None)
    minimize_defaults = (None, None, (), None, None, None)
    solver_defaults = (None, (), 1.48e-8, 500, 0)
    result = [
        (
            _cosmology,
            "z_at_value",
            _ASTROPY_OPTIMIZE,
            "z_at_value",
            scalar_defaults,
            {"verbose": False},
        ),
        (
            _ASTROPY_OPTIMIZE,
            "z_at_value",
            _ASTROPY_OPTIMIZE,
            "z_at_value",
            scalar_defaults,
            {"verbose": False},
        ),
        (
            _ASTROPY_OPTIMIZE,
            "_z_at_scalar_value",
            _ASTROPY_OPTIMIZE,
            "_z_at_scalar_value",
            (*scalar_defaults, False),
            None,
        ),
        (
            _public_optimize,
            "minimize_scalar",
            _MINIMIZE,
            "minimize_scalar",
            minimize_defaults,
            None,
        ),
        (
            _MINIMIZE,
            "minimize_scalar",
            _MINIMIZE,
            "minimize_scalar",
            minimize_defaults,
            None,
        ),
        (
            _MINIMIZE,
            "_recover_from_bracket_error",
            _OPTIMIZE,
            "_recover_from_bracket_error",
            None,
            None,
        ),
        (
            _OPTIMIZE,
            "_recover_from_bracket_error",
            _OPTIMIZE,
            "_recover_from_bracket_error",
            None,
            None,
        ),
        (
            _MINIMIZE,
            "_minimize_scalar_brent",
            _OPTIMIZE,
            "_minimize_scalar_brent",
            solver_defaults,
            None,
        ),
        (
            _OPTIMIZE,
            "_minimize_scalar_brent",
            _OPTIMIZE,
            "_minimize_scalar_brent",
            solver_defaults,
            None,
        ),
        (
            _OPTIMIZE,
            "bracket",
            _OPTIMIZE,
            "bracket",
            (0.0, 1.0, (), 110.0, 1000),
            None,
        ),
    ]
    for name, defaults in (
        ("__init__", ((), 1.48e-8, 500, 0, 0)),
        ("set_bracket", (None,)),
        ("get_bracket_info", None),
        ("optimize", None),
        ("get_result", (False,)),
    ):
        result.append((_BRENT, name, _OPTIMIZE, f"Brent.{name}", defaults, None))
    return result


def _capture_roles():
    try:
        if not _runtime_ready() or type(_BRENT) is not type:
            return None
        if (
            _BRENT.__module__ != _OPTIMIZE.__name__
            or _BRENT.__qualname__ != "Brent"
            or _BRENT.__bases__ != (object,)
            or vars(_BRENT).keys() != _BRENT_ATTRIBUTES
        ):
            return None
        expected_codes = {}
        for name, digest in _SOURCE_SHA256.items():
            module = sys.modules[name]
            path = Path(module.__file__)
            source = path.read_bytes()
            if hashlib.sha256(source).hexdigest() != digest:
                return None
            # Do not inherit future flags from this guard's compilation context.
            compiled = compile(source, str(module.__file__), "exec", dont_inherit=True)
            expected_codes[name] = {code.co_qualname: code for code in _codes(compiled)}

        roles = []
        for owner, name, defining_module, qualname, defaults, keywords in _specifications():
            function = vars(owner).get(name)
            if (
                type(function) is not types.FunctionType
                or function.__globals__ is not vars(defining_module)
                or function.__module__ != defining_module.__name__
                or function.__qualname__ != qualname
                or function.__closure__ is not None
                or function.__code__ != expected_codes[defining_module.__name__].get(qualname)
                or not _literal_equal(function.__defaults__, defaults)
                or not _keywords_equal(function.__kwdefaults__, keywords)
            ):
                return None
            roles.append(
                (
                    owner,
                    name,
                    function,
                    function.__code__,
                    function.__defaults__,
                    function.__kwdefaults__,
                    dict(function.__kwdefaults__ or {}),
                )
            )
        if (
            _REFERENCE is not vars(_ASTROPY_OPTIMIZE).get("z_at_value")
            or vars(_MINIMIZE).get("np") is not np
            or vars(_OPTIMIZE).get("np") is not np
            or vars(_ASTROPY_OPTIMIZE).get("np") is not np
        ):
            return None
        return tuple(roles)
    except (AttributeError, ImportError, KeyError, OSError, SyntaxError, TypeError, ValueError):
        return None


_ROLES = _capture_roles()
_GLOBAL_BINDINGS = (
    (_OPTIMIZE, "Brent", _BRENT),
    (_ASTROPY_OPTIMIZE, "np", np),
    (_MINIMIZE, "np", np),
    (_OPTIMIZE, "np", np),
)


def reference_ready() -> bool:
    """Whether the current scalar reference has the audited Brent semantics."""
    if _ROLES is None or not _runtime_ready() or reference_z_at_value is not _REFERENCE:
        return False
    if any(vars(owner).get(name) is not value for owner, name, value in _GLOBAL_BINDINGS):
        return False
    if _BRENT.__bases__ != (object,) or vars(_BRENT).keys() != _BRENT_ATTRIBUTES:
        return False
    for owner, name, function, code, defaults, keywords, keyword_values in _ROLES:
        current = vars(owner).get(name)
        if (
            current is not function
            or current.__code__ is not code
            or current.__defaults__ is not defaults
            or current.__kwdefaults__ is not keywords
            or not _keywords_equal(current.__kwdefaults__, keyword_values if keywords else None)
        ):
            return False
    return True
