"""Admission for the ordinary canonical forward methods used by batched Brent.

This guard reads method bindings and instance dictionaries without evaluating
cosmology properties or calling forward functions. It rejects changes to the
listed Python hooks, decorator targets, and scalar inverse callbacks, including
replacements made before this module imports. Installed sources and extension
implementations are assumed immutable. This is not an audit of every
transitive descriptor, numerical-library global, or hidden mutable cache.
"""

from __future__ import annotations

import importlib
import inspect
import sys
import types
from functools import cached_property
from pathlib import Path

import astropy.cosmology as _reference
import numpy as np
from astropy import constants as _constants
from astropy import units as u

_FAST = importlib.import_module("rastropy.cosmology")
_BASE = importlib.import_module("astropy.cosmology._src.flrw.base")
_LAMBDA = importlib.import_module("astropy.cosmology._src.flrw.lambdacdm")
_UTILS = importlib.import_module("astropy.cosmology._src.utils")
_SCALAR = importlib.import_module("astropy.cosmology._src.flrw.scalar_inv_efuncs")
_REALIZATIONS = importlib.import_module("astropy.cosmology.realizations")
_DEPRECATIONS = importlib.import_module("astropy.cosmology._src.signature_deprecations")
_HUBBLE = importlib.import_module("astropy.cosmology._src.traits.hubble")
_CLASS = vars(_FAST).get("FlatLambdaCDM")
_REFERENCE_CLASS = vars(_LAMBDA).get("FlatLambdaCDM")
_NU_INFO = vars(_BASE).get("NeutrinoInfo")
_WRAPPER_TYPE = vars(_DEPRECATIONS).get("_depr_kws_wrap")
_NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
_PUBLIC = (
    "comoving_distance",
    "luminosity_distance",
    "distmod",
    "comoving_volume",
    "lookback_time",
    "age",
)
_HOOKS = (
    *_PUBLIC,
    "comoving_transverse_distance",
    "_comoving_transverse_distance_z1z2",
    "_comoving_distance_z1z2",
    "_integral_comoving_distance_z1z2",
    "_integral_comoving_distance_z1z2_scalar",
    "_age",
    "_lookback_time",
    "_integral_age",
    "_integral_lookback_time",
    "_lookback_time_integrand_scalar",
    "efunc",
    "inv_efunc",
    "nu_relative_density",
    "_native_model_eligible",
    "_native_redshifts",
    "_native_integrals",
    "_native_redshifts_tail67",
    "_native_endpoints_tail67",
    "_native_tail_integrals67",
)
_PHYSICS_HOOKS = (
    "hubble_time",
    "hubble_distance",
    "critical_density0",
    "Ok0",
    "Tnu0",
    "Ogamma0",
    "Onu0",
)
_REFERENCE_HOOKS = tuple(name for name in _HOOKS if not name.startswith("_native"))
_PHYSICS = (
    "H0",
    "Om0",
    "Tcmb0",
    "Neff",
    "m_nu",
    "Ob0",
    "Ode0",
    "_nu_info",
    "critical_density0",
    "Ogamma0",
    "Onu0",
    "Ok0",
)
_CANONICAL_PARAMETERS = {
    "Planck13": (67.77, 0.30712, 2.7255, 3.046, (0.0, 0.0, 0.06), 0.048252),
    "Planck15": (67.74, 0.3075, 2.7255, 3.046, (0.0, 0.0, 0.06), 0.0486),
    "Planck18": (67.66, 0.30966, 2.7255, 3.046, (0.0, 0.0, 0.06), 0.04897),
    "WMAP1": (72.0, 0.257, 2.725, 3.04, (0.0, 0.0, 0.0), 0.0436),
    "WMAP3": (70.1, 0.276, 2.725, 3.04, (0.0, 0.0, 0.0), 0.0454),
    "WMAP5": (70.2, 0.277, 2.725, 3.04, (0.0, 0.0, 0.0), 0.0459),
    "WMAP7": (70.4, 0.272, 2.725, 3.04, (0.0, 0.0, 0.0), 0.0455),
    "WMAP9": (69.32, 0.2865, 2.725, 3.04, (0.0, 0.0, 0.0), 0.04628),
}
_MODULES = (_FAST, _BASE, _LAMBDA, _UTILS, _HUBBLE)
_MISSING = object()


def _codes(code):
    yield code
    for constant in code.co_consts:
        if type(constant) is types.CodeType:
            yield from _codes(constant)


def _literal(value):
    """Snapshot ordinary literal callback state without invoking user equality."""
    if value is None or type(value) in (str, int, float, bool):
        return (type(value), value)
    if type(value) is np.float64:
        return (np.float64, value.tobytes())
    if type(value) in (tuple, list):
        return (type(value), tuple(_literal(item) for item in value))
    if type(value) is dict and all(type(key) is str for key in value):
        return (dict, tuple((key, _literal(item)) for key, item in sorted(value.items())))
    raise ValueError("nonliteral callback state")


def _physics_literal(value):
    """Read ordinary numerical state without descriptors or user comparisons."""
    if type(value) is u.Quantity:
        array = np.ndarray.view(value, np.ndarray)
        unit = vars(value).get("_unit")
        if type(unit) is u.CompositeUnit:
            state = vars(unit)
            unit_key = (
                u.CompositeUnit,
                _literal(state["_scale"]),
                tuple(id(base) for base in state["_bases"]),
                _literal(state["_powers"]),
            )
        elif type(unit) in (u.Unit, u.PrefixUnit, u.IrreducibleUnit):
            unit_key = (type(unit), id(unit))
        else:
            raise ValueError("nonstandard physical unit")
        return (u.Quantity, unit_key, array.dtype.str, array.shape, array.tobytes())
    if type(value) is np.ndarray:
        if value.dtype != np.dtype(np.float64):
            raise ValueError("nonstandard physical array")
        return (np.ndarray, value.dtype.str, value.shape, value.tobytes())
    if type(value) is _NU_INFO:
        return (_NU_INFO, tuple(_physics_literal(item) for item in value))
    return _literal(value)


def _capture_physics(name, model, original):
    state, reference_state = vars(model), vars(original)
    h0, om0, tcmb0, neff, masses, ob0 = _CANONICAL_PARAMETERS[name]
    expected = (h0 * (u.km / u.Mpc / u.s), om0, tcmb0 * u.K, neff, masses * u.eV, ob0)
    for key, value in zip(("H0", "Om0", "Tcmb0", "Neff", "m_nu", "Ob0"), expected):
        if _physics_literal(state[key]) != _physics_literal(value):
            raise ValueError("changed canonical parameters")
    physics = tuple((key, _physics_literal(state[key])) for key in _PHYSICS)
    if any(_physics_literal(reference_state[key]) != value for key, value in physics):
        raise ValueError("reference and fast physics differ")

    # These caches can legitimately be cold. Validate present values against
    # ordinary formulas without evaluating a property on either model.
    h0_value = state["H0"]
    optional = (
        ("hubble_time", _physics_literal((1 / h0_value).to(u.Gyr))),
        ("hubble_distance", _physics_literal((_constants.c / h0_value).to(u.Mpc))),
        ("Tnu0", _physics_literal(0.7137658555036082 * state["Tcmb0"])),
    )
    if any(
        key in dictionary and _physics_literal(dictionary[key]) != value
        for dictionary in (state, reference_state)
        for key, value in optional
    ):
        raise ValueError("changed physical cache")
    return physics, optional


def _physics_ready(state, physics, optional):
    return all(_physics_literal(state[key]) == value for key, value in physics) and all(
        key not in state or _physics_literal(state[key]) == value for key, value in optional
    )


def _capture():
    # Source compilation happens once; live checks compare identities and state.
    compiled = {}
    for module in _MODULES:
        source = Path(module.__file__).read_bytes()
        code = compile(source, str(module.__file__), "exec", dont_inherit=True)
        compiled[id(vars(module))] = {item.co_qualname: item for item in _codes(code)}

    functions, decorators, vectors, bindings, properties = [], [], [], [], []
    seen = set()

    def capture_function(function):
        if id(function) in seen:
            return
        seen.add(id(function))
        if type(function) is not types.FunctionType:
            raise ValueError("nonstandard Python hook")
        code = function.__code__
        expected = compiled.get(id(function.__globals__), {}).get(code.co_qualname)
        if expected is None or code != expected:
            raise ValueError("hook does not match installed source")
        defaults = (None,) if code.co_qualname == "FLRW.comoving_distance" else None
        if (
            _literal(function.__defaults__) != _literal(defaults)
            or function.__kwdefaults__ is not None
        ):
            raise ValueError("changed source defaults")
        closure = []
        for cell in function.__closure__ or ():
            value = cell.cell_contents
            if type(value) is types.FunctionType:
                capture_function(value)
                closure.append((cell, value, None))
            elif any(value is owner for owner in _CLASS.__mro__):
                closure.append((cell, value, None))
            else:
                closure.append((cell, value, _literal(value)))
        wrapped = vars(function).get("__wrapped__", _MISSING)
        if wrapped is not _MISSING:
            capture_callable(wrapped)
        vector = vars(function).get("__vectorized__", _MISSING)
        if vector is not _MISSING:
            if type(vector) is not np.vectorize or vector.pyfunc is not wrapped:
                raise ValueError("changed vectorized hook")
            vectors.append((vector, wrapped))
        functions.append(
            (
                function,
                code,
                function.__defaults__,
                function.__kwdefaults__,
                tuple(closure),
                wrapped,
                vector,
            )
        )

    def capture_callable(target):
        if type(target) is _WRAPPER_TYPE:
            if id(target) in seen:
                return
            seen.add(id(target))
            wrapped = target.wrapped
            if vars(target).get("__wrapped__") is not wrapped:
                raise ValueError("changed public decorator target")
            capture_callable(wrapped)
            decorators.append((target, wrapped, _literal(target.names), _literal(target.since)))
        else:
            capture_function(target)

    def capture_role(owner, name):
        raw = vars(owner)[name]
        if type(raw) is cached_property:
            target = raw.func
            if raw.attrname != name:
                raise ValueError("changed cached property")
            properties.append((raw, target, name))
        else:
            target = raw.__func__ if type(raw) is staticmethod else raw
        capture_callable(target)
        bindings.append((owner, name, raw))

    if (
        not isinstance(_CLASS, type)
        or type(_CLASS) is not type(vars(_LAMBDA)["FlatLambdaCDM"])
        or _CLASS.__module__ != _FAST.__name__
        or _CLASS.__bases__ != (_REFERENCE_CLASS,)
        or vars(_reference).get("FlatLambdaCDM") is not _REFERENCE_CLASS
    ):
        raise ValueError("nonstandard fast class")
    for owner in _CLASS.__mro__:
        for name in _HOOKS:
            if name in vars(owner):
                capture_role(owner, name)
    for name in ("_realization_integral_key", "_lambda_physics_key", "_aszarr"):
        capture_role(_FAST, name)
    for cls in (_CLASS, _REFERENCE_CLASS):
        for name in _PHYSICS_HOOKS:
            owner = next(owner for owner in cls.__mro__ if name in vars(owner))
            capture_role(owner, name)

    models = []
    for name in _NAMES:
        model = vars(_FAST).get(name)
        original = vars(_REALIZATIONS).get(name)
        if type(model) is not _CLASS or type(original) is not _REFERENCE_CLASS:
            raise ValueError("noncanonical realization")
        state, reference_state = vars(model), vars(original)
        scalar = state.get("_inv_efunc_scalar")
        scalar_name = getattr(scalar, "__name__", None)
        if (
            type(scalar).__name__ != "cython_function_or_method"
            or getattr(scalar, "__module__", None) != _SCALAR.__name__
            or scalar_name not in ("flcdm_inv_efunc", "flcdm_inv_efunc_nomnu")
            or scalar is not vars(_SCALAR).get(scalar_name)
            or scalar is not reference_state.get("_inv_efunc_scalar")
            or _literal(state.get("_inv_efunc_scalar_args"))
            != _literal(reference_state.get("_inv_efunc_scalar_args"))
            or any(hook in state for hook in _HOOKS)
        ):
            raise ValueError("nonstandard scalar callback")
        physics, optional = _capture_physics(name, model, original)
        models.append(
            (
                name,
                model,
                original,
                scalar,
                _literal(state["_inv_efunc_scalar_args"]),
                physics,
                optional,
            )
        )
    resolutions = tuple(
        (name, inspect.getattr_static(_CLASS, name)) for name in (*_HOOKS, *_PHYSICS_HOOKS)
    )
    return (
        tuple(bindings),
        tuple(functions),
        tuple(decorators),
        tuple(vectors),
        tuple(models),
        resolutions,
        _CLASS.__bases__,
        tuple(properties),
        tuple(
            (name, inspect.getattr_static(_REFERENCE_CLASS, name))
            for name in (*_REFERENCE_HOOKS, *_PHYSICS_HOOKS)
        ),
        _REFERENCE_CLASS.__bases__,
    )


try:
    _STATE = _capture()
except (AttributeError, KeyError, OSError, SyntaxError, TypeError, ValueError):
    _STATE = None


def resolve_forward(func):
    """Return the audited Fast evaluator for an exact canonical bound method.

    Original Astropy realizations retain all scalar evaluations on the caller's
    original method. Their vector evaluator uses a private exact-Fast instance
    with a shallow copy of the admitted counterpart's dictionary, so ordinary
    cached-property writes stay private. Shared parameter, neutrino, callback and
    metadata fields are assumed read-only by the audited forward methods; native
    neutrino arrays enter through read-only bindings. This does not isolate
    arbitrary mutable library globals or concurrent mutation.

    The returned method is suitable only for vector forward work performed after
    ordinary public-call admission. No original or global Fast model or registry
    is modified, and no forward function or model property is evaluated here.
    """
    if _STATE is None or type(func) is not types.MethodType:
        return None
    (
        bindings,
        functions,
        decorators,
        vectors,
        models,
        resolutions,
        bases,
        properties,
        reference_resolutions,
        reference_bases,
    ) = _STATE
    model = func.__self__
    matched = next((item for item in models if model is item[1] or model is item[2]), None)
    if matched is None:
        return None
    original_input = model is matched[2]
    owner = _REFERENCE_CLASS if original_input else _CLASS
    try:
        if any(sys.modules.get(module.__name__) is not module for module in _MODULES):
            return None
        if vars(_FAST).get("FlatLambdaCDM") is not _CLASS or type(model) is not owner:
            return None
        if _CLASS.__bases__ != bases or any(
            inspect.getattr_static(_CLASS, name) is not raw for name, raw in resolutions
        ):
            return None
        if (
            vars(_LAMBDA).get("FlatLambdaCDM") is not _REFERENCE_CLASS
            or vars(_reference).get("FlatLambdaCDM") is not _REFERENCE_CLASS
            or _REFERENCE_CLASS.__bases__ != reference_bases
            or any(
                inspect.getattr_static(_REFERENCE_CLASS, name) is not raw
                for name, raw in reference_resolutions
            )
        ):
            return None
        state = vars(model)
        if any(hook in state for hook in _HOOKS):
            return None
        method_name = next(
            (name for name in _PUBLIC if func.__func__ is inspect.getattr_static(owner, name)),
            None,
        )
        if method_name is None:
            return None
        for owner, name, raw in bindings:
            if vars(owner).get(name) is not raw:
                return None
        for function, code, defaults, keywords, closure, wrapped, vector in functions:
            if (
                function.__code__ is not code
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not keywords
                or vars(function).get("__wrapped__", _MISSING) is not wrapped
                or vars(function).get("__vectorized__", _MISSING) is not vector
            ):
                return None
            for cell, value, literal in closure:
                if cell.cell_contents is not value:
                    return None
                if literal is not None and _literal(cell.cell_contents) != literal:
                    return None
        for decorator, wrapped, names, since in decorators:
            if (
                decorator.wrapped is not wrapped
                or vars(decorator).get("__wrapped__") is not wrapped
                or _literal(decorator.names) != names
                or _literal(decorator.since) != since
            ):
                return None
        if any(vector.pyfunc is not wrapped for vector, wrapped in vectors):
            return None
        if any(raw.func is not target or raw.attrname != name for raw, target, name in properties):
            return None
        for name, canonical, original, scalar, args, physics, optional in models:
            if model is canonical or model is original:
                if (
                    vars(_FAST).get(name) is canonical
                    and vars(_REALIZATIONS).get(name) is original
                    and vars(_reference).get(name, original) is original
                    and vars(canonical).get("_inv_efunc_scalar") is scalar
                    and vars(original).get("_inv_efunc_scalar") is scalar
                    and vars(_SCALAR).get(scalar.__name__) is scalar
                    and _literal(vars(canonical).get("_inv_efunc_scalar_args")) == args
                    and _literal(vars(original).get("_inv_efunc_scalar_args")) == args
                    and not any(hook in vars(canonical) for hook in _HOOKS)
                    and not any(hook in vars(original) for hook in _HOOKS)
                    and _physics_ready(vars(canonical), physics, optional)
                    and _physics_ready(vars(original), physics, optional)
                ):
                    if not original_input:
                        return func
                    # Bypass constructors, copying protocols and model attribute
                    # hooks. Only the fresh instance's ordinary dictionary can
                    # receive new property caches during vector evaluation.
                    scratch = object.__new__(_CLASS)
                    object.__getattribute__(scratch, "__dict__").update(vars(canonical))
                    return types.MethodType(func.__func__, scratch)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    return None


def forward_ready(func) -> bool:
    """Whether an exact Fast bound method retains the audited forward hooks."""
    return (
        type(func) is types.MethodType
        and type(func.__self__) is _CLASS
        and resolve_forward(func) is not None
    )
