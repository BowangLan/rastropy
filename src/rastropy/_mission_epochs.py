"""Private identity-issued admission for released declarative mission epochs.

No optional package is imported. Certificate checks inspect exact dictionaries
and inherited source/code objects; they never evaluate an epoch property.
"""

import ast
import functools
import hashlib
import struct
import sys
import types
import weakref
from abc import ABCMeta
from pathlib import Path

_TIME_SHA = "3e27e44934c7a4496d608ddc496e0c5828b38bd67d3c91e60d9db5fc6a18eea5"
_FORMATS_SHA = "6d5af54b03ba0990d75cd498715f0dfc4f2c3b7b021c8579310c2792c4cc0163"
_DECORATORS_SHA = "33886e50f478b7a0296338457984aeadac69bde8afc86832fd81c07467d857bf"
_ISSUED = weakref.WeakKeyDictionary()
_ANCHORS = None
_AUTH_CACHE = None
_GETLOCAL = getattr(getattr(sys, "monitoring", None), "get_local_events", None)
_EXPECTED_ISSUED = _ISSUED


class _EpochProof:
    __slots__ = ("__weakref__",)

    def __new__(cls):
        raise TypeError("mission epoch proofs are issued only by the source checker")


def _source(module, expected):
    raw = vars(module)
    filename = raw.get("__file__")
    if type(filename) is not str:
        return None
    data = Path(filename).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        return None
    return data, filename


def _codes(data, filename):
    result = {}

    def visit(code):
        result[(code.co_qualname, code.co_firstlineno)] = code
        for value in code.co_consts:
            if type(value) is types.CodeType:
                visit(value)

    visit(compile(data, filename, "exec", dont_inherit=True))
    return result


def _declarations(data):
    module = ast.parse(data)
    declarations = {}
    for node in module.body:
        if isinstance(node, ast.ClassDef):
            if (
                node.name not in ("TimeBKJD", "TimeBTJD")
                or node.decorator_list
                or node.keywords
                or len(node.bases) != 1
                or not isinstance(node.bases[0], ast.Name)
                or node.bases[0].id != "TimeFromEpoch"
            ):
                return None
            values = {"__module__": "lightkurve.time"}
            for item in node.body:
                if isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant):
                    if type(item.value.value) is not str or "__doc__" in values:
                        return None
                    values["__doc__"] = item.value.value
                elif (
                    isinstance(item, ast.Assign)
                    and len(item.targets) == 1
                    and isinstance(item.targets[0], ast.Name)
                ):
                    values[item.targets[0].id] = ast.literal_eval(item.value)
                else:
                    return None
            declarations[node.name] = values
    return declarations if set(declarations) == {"TimeBKJD", "TimeBTJD"} else None


def _same_value(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is float:
        return struct.pack("=d", actual) == struct.pack("=d", expected)
    return actual == expected


def _class_dict_same(cls, saved):
    current = vars(cls)
    return set(current) == set(saved) and all(
        current[name] is value for name, value in saved.items()
    )


def _class_keys(data, name):
    node = next(
        item
        for item in ast.parse(data).body
        if isinstance(item, ast.ClassDef) and item.name == name
    )
    result = {"__module__", "__doc__", "__dict__", "__weakref__"}
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result.add(item.name)
        elif isinstance(item, ast.Assign):
            result.update(target.id for target in item.targets if isinstance(target, ast.Name))
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            result.add(item.target.id)
    return result


def _function_states(classes, modules, code_maps, classproperty):
    functions, wrappers, seen = [], [], set()

    def visit(value):
        if type(value) in (staticmethod, classmethod):
            visit(value.__func__)
        elif type(value) is functools._lru_cache_wrapper:
            wrapped = vars(value).get("__wrapped__")
            if type(wrapped) is not types.FunctionType:
                raise ValueError("unqualified cached inherited method")
            wrappers.append((value, wrapped))
            visit(wrapped)
        elif type(value) in (property, classproperty):
            for function in (value.fget, value.fset, value.fdel):
                if function is not None:
                    visit(function)
        elif type(value) is types.FunctionType and id(value) not in seen:
            seen.add(id(value))
            module = next((m for m in modules if value.__globals__ is vars(m)), None)
            if module is None:
                raise ValueError("unqualified inherited format function")
            code = value.__code__
            if code != code_maps[module].get((code.co_qualname, code.co_firstlineno)):
                raise ValueError("inherited format code differs from pinned source")
            cells = tuple((cell, cell.cell_contents) for cell in (value.__closure__ or ()))
            wrapped = vars(value).get("__wrapped__")
            kw = value.__kwdefaults__
            if kw is not None and type(kw) is not dict:
                raise ValueError("unqualified inherited keyword defaults")
            functions.append(
                (
                    value,
                    code,
                    value.__defaults__,
                    kw,
                    None if kw is None else tuple(kw.items()),
                    cells,
                    wrapped,
                )
            )
            if wrapped is not None:
                visit(wrapped)
            for _, content in cells:
                if type(content) is types.FunctionType:
                    visit(content)

    for cls in classes:
        for value in vars(cls).values():
            visit(value)
    return tuple(functions), tuple(wrappers)


def _functions_same(states):
    for function, code, defaults, kw, kw_items, cells, wrapped in states:
        if (
            function.__code__ is not code
            or function.__defaults__ is not defaults
            or function.__kwdefaults__ is not kw
            or vars(function).get("__wrapped__") is not wrapped
            or any(cell.cell_contents is not value for cell, value in cells)
        ):
            return False
        if kw is not None and (
            set(kw) != {name for name, _ in kw_items}
            or any(kw[name] is not value for name, value in kw_items)
        ):
            return False
    return True


def _record():
    names = (
        "lightkurve",
        "lightkurve.time",
        "astropy",
        "astropy.time.formats",
        "astropy.time.core",
        "astropy.time",
        "astropy.utils.decorators",
        "numpy",
    )
    modules = tuple(sys.modules.get(name) for name in names)
    if any(type(module) is not types.ModuleType for module in modules):
        return None
    package, mission, astropy, formats, core, frontend, decorators, numpy = modules
    if not _same_value(vars(package).get("__version__"), "2.6.0") or not _same_value(
        vars(astropy).get("__version__"), "7.2.4"
    ):
        return None
    if not _same_value(vars(mission).get("__name__"), "lightkurve.time") or "__getattr__" in vars(
        mission
    ):
        return None
    payloads = tuple(
        _source(module, digest)
        for module, digest in (
            (mission, _TIME_SHA),
            (formats, _FORMATS_SHA),
            (decorators, _DECORATORS_SHA),
        )
    )
    if any(value is None for value in payloads):
        return None
    declarations = _declarations(payloads[0][0])
    if declarations is None:
        return None
    base = tuple(vars(formats).get(name) for name in ("TimeFormat", "TimeNumeric", "TimeFromEpoch"))
    descriptor = vars(decorators).get("classproperty")
    if any(type(cls) is not type for cls in (*base, descriptor)):
        return None
    if tuple(cls.__bases__ for cls in base) != ((object,), (base[0],), (base[1],)):
        return None
    if descriptor.__bases__ != (property,) or vars(mission).get("TimeFromEpoch") is not base[2]:
        return None
    if any(
        set(vars(cls)) - _class_keys(payloads[1][0], name)
        for name, cls in zip(("TimeFormat", "TimeNumeric", "TimeFromEpoch"), base, strict=True)
    ):
        return None
    if set(vars(descriptor)) - _class_keys(payloads[2][0], "classproperty"):
        return None
    time = vars(core).get("Time")
    array = vars(numpy).get("ndarray")
    if (
        type(time) is not ABCMeta
        or time.__bases__ != (vars(core).get("TimeBase"),)
        or vars(time).get("__module__") != "astropy.time.core"
        or vars(frontend).get("Time") is not time
        or type(array) is not type
    ):
        return None
    registry = vars(time).get("FORMATS")
    if type(registry) is not dict or vars(formats).get("TIME_FORMATS") is not registry:
        return None
    epochs = tuple(vars(mission).get(name) for name in ("TimeBKJD", "TimeBTJD"))
    for name, cls in zip(("TimeBKJD", "TimeBTJD"), epochs, strict=True):
        if type(cls) is not type or cls.__bases__ != (base[2],):
            return None
        current, expected = vars(cls), declarations[name]
        if set(current) != set(expected) or any(
            not _same_value(current[key], value) for key, value in expected.items()
        ):
            return None
        if registry.get(expected["name"]) is not cls:
            return None
    code_maps = {
        module: _codes(*source)
        for module, source in zip((formats, decorators), payloads[1:], strict=True)
    }
    classes = (*base, descriptor)
    states, wrappers = _function_states(classes, (formats, decorators), code_maps, descriptor)
    epoch_property = vars(base[2]).get("_epoch")
    if type(epoch_property) is not descriptor:
        return None
    property_raw = vars(epoch_property)
    if property_raw.get("_lazy") is not True or type(property_raw.get("_cache")) is not dict:
        return None
    return {
        "modules": tuple(zip(names, modules, strict=True)),
        "epochs": epochs,
        "sources": tuple(
            zip(
                (mission, formats, decorators),
                (_TIME_SHA, _FORMATS_SHA, _DECORATORS_SHA),
                strict=True,
            )
        ),
        "class_states": tuple(
            (cls, dict(vars(cls)), cls.__bases__, cls.__mro__) for cls in (*classes, *epochs)
        ),
        "functions": states,
        "registry": registry,
        "Time": time,
        "array": array,
        "cached_wrappers": wrappers,
        "bindings": tuple(
            (module, name, value)
            for module, name, value in (
                (mission, "TimeFromEpoch", base[2]),
                (mission, "TimeBKJD", epochs[0]),
                (mission, "TimeBTJD", epochs[1]),
                (formats, "TimeFormat", base[0]),
                (formats, "TimeNumeric", base[1]),
                (formats, "TimeFromEpoch", base[2]),
                (decorators, "classproperty", descriptor),
                (core, "Time", time),
                (frontend, "Time", time),
                (numpy, "ndarray", array),
                (package, "__version__", vars(package)["__version__"]),
                (astropy, "__version__", vars(astropy)["__version__"]),
            )
        ),
        "epoch_property": epoch_property,
        "epoch_lock": property_raw.get("_lock"),
    }


def _record_same(record):
    if any(sys.modules.get(name) is not module for name, module in record["modules"]):
        return False
    if any(_source(module, digest) is None for module, digest in record["sources"]):
        return False
    if any(
        type(cls) is not type
        or cls.__bases__ != bases
        or cls.__mro__ != mro
        or not _class_dict_same(cls, saved)
        for cls, saved, bases, mro in record["class_states"]
    ):
        return False
    if not _functions_same(record["functions"]):
        return False
    if any(
        _GETLOCAL(tool, state[1])
        for tool in range(6)
        for state in record["functions"]
    ):
        return False
    if any(
        vars(wrapper).get("__wrapped__") is not wrapped
        for wrapper, wrapped in record["cached_wrappers"]
    ):
        return False
    if any(vars(module).get(name) is not value for module, name, value in record["bindings"]):
        return False
    registry = vars(record["Time"]).get("FORMATS")
    if registry is not record["registry"] or type(registry) is not dict:
        return False
    if any(
        registry.get(name) is not cls
        for name, cls in zip(("bkjd", "btjd"), record["epochs"], strict=True)
    ):
        return False
    raw = vars(record["epoch_property"])
    return (
        raw.get("_lazy") is True
        and type(raw.get("_cache")) is dict
        and raw.get("_lock") is record["epoch_lock"]
    )


def _pristine():
    return (
        sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and type(sys.modules) is dict
        and _GETLOCAL is not None
        and getattr(getattr(sys, "monitoring", None), "get_local_events", None) is _GETLOCAL
        and _ISSUED is _EXPECTED_ISSUED
        and type(_ISSUED) is weakref.WeakKeyDictionary
        and _EpochProof.__hash__ is object.__hash__
        and _EpochProof.__eq__ is object.__eq__
        and all(
            globals().get(name) is function and function.__code__ is code
            for name, function, code in _LOCAL
        )
    )


def _lightkurve_epoch_formats():
    """Issue a private proof, or return None without importing Lightkurve."""
    global _ANCHORS, _AUTH_CACHE
    try:
        if not _pristine():
            return None
        record = _AUTH_CACHE if _AUTH_CACHE is not None else _record()
        if record is None or not _record_same(record):
            return None
        _AUTH_CACHE = record
        anchors = tuple(record["epochs"]) + tuple(item[0] for item in record["class_states"])
        if _ANCHORS is not None and any(a is not b for a, b in zip(anchors, _ANCHORS, strict=True)):
            return None
        _ANCHORS = anchors
        proof = object.__new__(_EpochProof)
        _ISSUED[proof] = record
        return proof
    except Exception:
        return None


def _validated_lightkurve_formats(proof):
    """Validate issued identity and live source/class/code without getters."""
    try:
        if not _pristine() or type(proof) is not _EpochProof:
            return None
        record = _ISSUED.get(proof)
        return record["epochs"] if record is not None and _record_same(record) else None
    except Exception:
        return None


def _epoch_instance(proof, value):
    classes = _validated_lightkurve_formats(proof)
    if classes is None or type(value) not in classes:
        return False
    raw = object.__getattribute__(value, "__dict__")
    if set(raw) != {"_scale", "_precision", "_in_subfmt", "_out_subfmt", "_jd1", "_jd2"}:
        return False
    record = _ISSUED.get(proof)
    return (
        type(raw["_jd1"]) is type(raw["_jd2"]) is record["array"]
        and (raw["_scale"] is None or type(raw["_scale"]) is str)
        and type(raw["_precision"]) in (int, bool)
        and type(raw["_in_subfmt"]) is type(raw["_out_subfmt"]) is str
    )


def _own_codes():
    result = {}

    def visit(code):
        if id(code) in result:
            return
        result[id(code)] = code
        for item in code.co_consts:
            if type(item) is types.CodeType:
                visit(item)

    for _, _, code in _LOCAL:
        visit(code)
    visit(_EpochProof.__new__.__code__)
    return tuple(result.values())


_LOCAL = tuple(
    (name, value, value.__code__)
    for name, value in tuple(globals().items())
    if type(value) is types.FunctionType and value.__globals__ is globals()
)
_CODE_FAMILY = _own_codes()
