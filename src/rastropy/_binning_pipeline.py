# ruff: noqa: E402
"""Guarded ownership of original aggregate aliases and exact gap workpoints.

Only __code__ is owned. Source-authenticated preparation is reused; every
owner has a fresh weak helper and code constant, without cached user results.
"""

if "_BINNING_PIPELINE_INITIALIZED" in globals():
    raise RuntimeError("binning pipeline ownership module cannot be reloaded")
_BINNING_PIPELINE_INITIALIZED = True

import ast
import hashlib
import sys
import threading
import types
import weakref
from collections import Counter
from contextvars import ContextVar
from pathlib import Path

REFERENCE_SHA = "8264807e647dc498bd4c953a196b92a524a4ed64bc91c10aa14cf4c25797211c"
ENTRY_SHA = "2fc2276b37abcce49a75917c6f0703eaa427b2a00697fb1acd576bed7f4d4f9c"
VENDOR_SHA = "2903ad16d5a803e0479376435f5b661eb3bf7382e399bb7bfdd32c896ce70751"
SENTINEL = "__RASTROPY_202_GAP_CALLABLE_CONSTANT_9793d588__"
LOCAL = "__rastropy202_gap_callable__"
_CONTEXT, _LOCK, _ACTIVE = (
    ContextVar("rastropy_binning_pipeline_owner", default=None),
    threading.Lock(),
    None,
)
_PREPARATION_LOCK = threading.Lock()
_PREPARATION_CACHE = None
_VENDOR_CODE_CACHE = None


class ScopeError(RuntimeError):
    pass


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _codes(code):
    yield code
    for value in code.co_consts:
        if type(value) is types.CodeType:
            yield from _codes(value)


def _compile_template(original, source):
    """Compile only; retain all other statement ASTs and source locations."""
    assert hashlib.sha256(source).hexdigest() == REFERENCE_SHA
    filename = original.__code__.co_filename
    original_module = compile(source, filename, "exec", dont_inherit=True)
    canonical = next(c for c in _codes(original_module) if c.co_qualname == "aggregate_downsample")
    assert original.__code__ == canonical and not canonical.co_freevars
    tree = ast.parse(source, filename=filename)
    function = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "aggregate_downsample"
    )
    positions = [
        (i, n)
        for i, n in enumerate(function.body)
        if isinstance(n, ast.For)
        and isinstance(n.iter, ast.Name)
        and n.iter.id == "noncontiguous_bins_indices"
    ]
    assert len(positions) == 1 and LOCAL not in canonical.co_varnames
    position, loop = positions[0]
    assert not any(
        isinstance(n, ast.Name)
        and isinstance(n.ctx, ast.Load)
        and n.id in {"ind", "delete_indices", LOCAL}
        for later in function.body[position + 1 :]
        for n in ast.walk(later)
    )
    before = [ast.dump(node, include_attributes=True) for node in function.body]
    names = (
        "keep",
        "rel_ts_sorted_time",
        "rel_bin_start",
        "rel_bin_end",
        "noncontiguous_bins_indices",
        "aggregate_func",
    )
    call = ast.Expr(
        ast.Call(
            ast.NamedExpr(ast.Name(LOCAL, ast.Store()), ast.Constant(SENTINEL)),
            [ast.Name(name, ast.Load()) for name in names],
            [],
        )
    )
    function.body[position] = ast.copy_location(call, loop)
    ast.fix_missing_locations(function)
    assert all(
        ast.dump(node, include_attributes=True) == before[i]
        for i, node in enumerate(function.body)
        if i != position
    )
    module = compile(
        ast.Module(body=[function], type_ignores=[]), filename, "exec", dont_inherit=True
    )
    template = next(c for c in module.co_consts if type(c) is types.CodeType)
    positions = [
        i for i, value in enumerate(template.co_consts) if type(value) is str and value == SENTINEL
    ]
    assert len(positions) == 1 and not template.co_freevars
    assert (
        template.co_argcount,
        template.co_posonlyargcount,
        template.co_kwonlyargcount,
        template.co_varnames[: template.co_argcount + template.co_kwonlyargcount],
    ) == (
        canonical.co_argcount,
        canonical.co_posonlyargcount,
        canonical.co_kwonlyargcount,
        canonical.co_varnames[: canonical.co_argcount + canonical.co_kwonlyargcount],
    )
    return (
        template,
        positions[0],
        (
            tuple(
                {
                    "replaced_statement": position,
                    "unaffected_statement_count": len(before) - 1,
                    "unaffected_AST_and_locations_exact": True,
                    "helper_in_code_constants": True,
                    "original_global_injected": False,
                    "additional_local": LOCAL,
                }.items()
            )
        ),
    )


def _bind_template(template, position, helper):
    assert type(template) is types.CodeType
    assert type(template.co_consts[position]) is str and template.co_consts[position] == SENTINEL
    constants = list(template.co_consts)
    constants[position] = helper
    return template.replace(co_consts=tuple(constants))


def compile_workpoint(original, source, helper):
    """Compile-only compatibility path; owners use the authenticated template cache."""
    template, position, proof = _compile_template(original, source)
    return _bind_template(template, position, helper), dict(proof)


def _function_state(function):
    kw = function.__kwdefaults__
    return (
        function,
        function.__code__,
        function.__defaults__,
        kw,
        None if kw is None else tuple(kw.items()),
    )


def _state_matches(state, *, code=None):
    function, original_code, defaults, kw, items = state
    if (
        type(function) is not types.FunctionType
        or function.__code__ is not (original_code if code is None else code)
        or function.__defaults__ is not defaults
        or function.__kwdefaults__ is not kw
    ):
        return False
    return kw is None or (
        type(kw) is dict
        and len(kw) == len(items)
        and all(type(k) is str for k in kw)
        and all(k in kw and kw[k] is v for k, v in items)
    )


def _freeze_config(value):
    """Freeze source-derived config containers, never user input."""
    if type(value) is dict:
        return types.MappingProxyType({k: _freeze_config(v) for k, v in value.items()})
    if type(value) in (list, tuple):
        return tuple(_freeze_config(v) for v in value)
    return value


def _class_source_states(cls, module, source):
    assert type(module) is types.ModuleType and type(cls) is type
    assert cls.__bases__ == (object,) and cls.__module__ == module.__name__
    tree = ast.parse(source)
    node = next(n for n in tree.body if type(n) is ast.ClassDef and n.name == "GapEntry")
    names = {n.name for n in node.body if type(n) is ast.FunctionDef}
    assert set(vars(cls)) == names | {"__module__", "__doc__", "__dict__", "__weakref__"}
    codes = {
        (c.co_qualname, c.co_firstlineno): c
        for c in _codes(compile(source, module.__file__, "exec", dont_inherit=True))
    }
    states = []
    for name in names:
        fn = vars(cls)[name]
        assert type(fn) is types.FunctionType and fn.__globals__ is vars(module)
        assert fn.__code__ == codes[(fn.__qualname__, fn.__code__.co_firstlineno)]
        states.append((name, _function_state(fn)))
    return tuple(states), tuple(vars(cls).items())


def _preparation_valid(packet, original, *, code=None, check_files=True):
    """Validate before reusing canonical preparation; no scientific callbacks."""
    if (
        type(packet) is not types.MappingProxyType
        or not _state_matches(packet["original_state"], code=code)
        or original is not packet["original_state"][0]
        or original.__name__ != "aggregate_downsample"
        or original.__qualname__ != "aggregate_downsample"
        or original.__globals__ is not vars(packet["module"])
    ):
        return False
    if any(
        sys.modules.get(module.__name__) is not module
        or type(vars(module).get("__file__")) is not str
        or vars(module).get("__file__") != filename
        for module, filename, _ in packet["sources"]
    ):
        return False
    if check_files and any(_digest(filename) != sha for _, filename, sha in packet["sources"]):
        return False
    cls, anchor = packet["entry_class"], packet["anchor"]
    if (
        vars(packet["entry_module"]).get("GapEntry") is not cls
        or type(anchor) is not cls
        or cls.__bases__ != (object,)
        or len(vars(cls)) != len(packet["class_seal"])
        or any(vars(cls).get(k) is not v for k, v in packet["class_seal"])
        or len(vars(anchor)) != len(packet["anchor_seal"])
        or any(vars(anchor).get(k) is not v for k, v in packet["anchor_seal"])
    ):
        return False
    if any(not _state_matches(state) for _, state in packet["class_states"]):
        return False
    if any(
        not _state_matches(state, code=code if state[0] is original else None)
        for state in packet["function_states"]
    ):
        return False
    if any(
        vars(packet["module"]).get(k) is not v
        for k, v in anchor.bindings.items()
        if k != "reduceat"
    ):
        return False
    if not anchor._reduceat_admitted():
        return False
    if any(vars(anchor.np).get(k) is not v for k, v in anchor.np_bindings.items()):
        return False
    return all(vars(m).get(k) is fn and fn.__code__ is c for m, k, fn, c in anchor.policy_functions)


def _build_preparation(module, cls, native, reduction_scope):
    entry_module = sys.modules[cls.__module__]
    assert type(entry_module) is types.ModuleType
    entry_filename = vars(entry_module).get("__file__")
    assert type(entry_filename) is str
    entry_source = Path(entry_filename).read_bytes()
    assert hashlib.sha256(entry_source).hexdigest() == ENTRY_SHA
    states, class_seal = _class_source_states(cls, entry_module, entry_source)
    filename = vars(module).get("__file__")
    assert type(filename) is str
    source = Path(filename).read_bytes()
    assert hashlib.sha256(source).hexdigest() == REFERENCE_SHA
    original = module.aggregate_downsample
    assert type(original) is types.FunctionType
    assert original.__name__ == original.__qualname__ == "aggregate_downsample"
    anchor = cls(native, reduction_scope=reduction_scope)
    template, position, proof = _compile_template(original, source)
    # The cache never calls forward_original/_call_admitted or stores their last state.
    del anchor.last
    for name, value in tuple(vars(anchor).items()):
        vars(anchor)[name] = _freeze_config(value)
    functions = [
        _function_state(fn) for fn in anchor.bindings.values() if type(fn) is types.FunctionType
    ]
    functions.extend(_function_state(fn) for _, _, fn, _ in anchor.policy_functions)
    sources = tuple(
        (m, vars(m)["__file__"], sha)
        for m, sha in (
            (module, REFERENCE_SHA),
            (entry_module, ENTRY_SHA),
            (anchor.formats_module, entry_module.FORMATS_SHA),
            (anchor.search_state[0], entry_module.FROMNUMERIC_SHA),
        )
    )
    packet = types.MappingProxyType(
        {
            "module": module,
            "original_state": _function_state(original),
            "anchor": anchor,
            "anchor_seal": tuple(vars(anchor).items()),
            "entry_module": entry_module,
            "entry_class": cls,
            "class_states": states,
            "class_seal": class_seal,
            "function_states": tuple(functions),
            "sources": sources,
            "template": template,
            "position": position,
            "proof": proof,
        }
    )
    assert _preparation_valid(packet, original)
    assert not any(type(v) is types.FunctionType for v in template.co_consts)
    return packet


def _get_preparation(module, cls, native, reduction_scope):
    global _PREPARATION_CACHE
    with _PREPARATION_LOCK:
        if _PREPARATION_CACHE is None:
            packet = _build_preparation(module, cls, native, reduction_scope)
            _PREPARATION_CACHE = packet
            return packet, False
        packet = _PREPARATION_CACHE
        assert packet["module"] is module and packet["entry_class"] is cls
        assert (
            packet["anchor"].native is native
            and packet["anchor"].reduction_scope is reduction_scope
        )
        assert _preparation_valid(packet, module.aggregate_downsample)
        return packet, True


def _vendor_codes(filename, source):
    global _VENDOR_CODE_CACHE
    with _PREPARATION_LOCK:
        if _VENDOR_CODE_CACHE is None or _VENDOR_CODE_CACHE[0] != filename:
            codes = types.MappingProxyType(
                {
                    c.co_qualname: c
                    for c in _codes(compile(source, filename, "exec", dont_inherit=True))
                }
            )
            _VENDOR_CODE_CACHE = (filename, codes)
        return _VENDOR_CODE_CACHE[1]


def _vendor_functions():
    module = sys.modules.get("lightkurve.lightcurve")
    if type(module) is not types.ModuleType:
        return []
    filename = vars(module).get("__file__")
    if type(filename) is not str:
        return []
    source = Path(filename).read_bytes()
    if hashlib.sha256(source).hexdigest() != VENDOR_SHA:
        return []
    codes = _vendor_codes(filename, source)
    result = []
    for name in ("rmse", "nanstd"):
        function, reduction = vars(module).get(name), vars(module).get(name + "_reduceat")
        if not all(
            type(fn) is types.FunctionType
            and fn.__globals__ is vars(module)
            and fn.__code__ == codes[fn.__name__]
            and fn.__defaults__ is None
            and fn.__kwdefaults__ is None
            for fn in (function, reduction)
        ):
            continue
        if vars(function).get("reduceat") is reduction:
            result.append((name, function, module, reduction))
    return result


class BinningPipelineScope:
    def __init__(self, *, mean=True):
        if type(mean) is not bool:
            raise TypeError("mean must be an actual bool")
        if type(self) is not _EXPECTED_CLASS:
            raise ScopeError("exact pipeline owner class required")
        self.active = self.entered = self.installed = self.restored = False
        self.owner = self.token = self.index_owner = None
        self.mean = self._mean_config = mean
        self.reduction_owner = self.reduction_before = None
        self.owns_reduction = False
        self.owns_index = False
        self.records, self.counts, self.issues = [], Counter(), []
        self.installed_code, self.monitor_codes = None, ()
        self.index_before, self.proof, self.unsupported_reason = None, {}, None
        self.preparation, self.preparation_cache_hit = None, False
        self.own_bindings, self.own_states = _OWN_BINDINGS, _OWN_STATES
        if _ACTIVE is not None:
            raise ScopeError("nested pipeline construction rejected")
        if not _OWN_BINDINGS_OK(self):
            self.unsupported_reason = "owner module or method bindings changed"
            return
        try:
            _PREPARE(self)
        except (
            AssertionError,
            OSError,
            AttributeError,
            KeyError,
            TypeError,
            ValueError,
            ImportError,
        ) as error:
            self.unsupported_reason = type(error).__name__ + ": " + str(error)
            self.installed_code, self.monitor_codes = None, ()

    def _prepare(self):
        # Import/authenticate all201 owners BEFORE Original's code is changed.
        from astropy.timeseries import downsample

        import rastropy.timeseries  # noqa: F401
        from rastropy import _ephemeris, _index_scope, _timeseries_scope
        from rastropy._timeseries_gap_entry import GapEntry

        self.module, self.original = downsample, downsample.aggregate_downsample
        assert type(self.original) is types.FunctionType
        assert self.original.__name__ == self.original.__qualname__ == "aggregate_downsample"
        self.epv, self.index_module, self.reduction_module = (
            _ephemeris,
            _index_scope,
            _timeseries_scope,
        )
        self.reduction_class = _timeseries_scope._EXPECTED_SCOPE_CLASS
        self.reduction_class_states = _timeseries_scope._SCOPE_METHOD_STATES
        assert _timeseries_scope.DownsamplingScope is self.reduction_class
        self.base_code = self.original.__code__
        self.defaults, self.kwdefaults = self.original.__defaults__, self.original.__kwdefaults__
        self.kwitems = tuple(self.kwdefaults.items())
        self.preparation, self.preparation_cache_hit = _get_preparation(
            downsample, GapEntry, _ephemeris.native, _timeseries_scope
        )
        self.entry = self.preparation["anchor"]
        self.gap_method = GapEntry._gap
        self.literal = types.FunctionType(self.entry.loop_code, vars(downsample))
        self.native = self.entry.native_fn
        self.vendor = _vendor_functions()
        self.reducers = [
            ("original_nanmean_reduceat", downsample.nanmean_reduceat),
            ("numpy_nanmean", self.entry.np.nanmean),
            ("numpy_nanmedian", self.entry.np.nanmedian),
        ]
        self.reducers += [("lightkurve_" + name, fn) for name, fn, _, _ in self.vendor]
        functions = [fn for fn in self.entry.bindings.values() if type(fn) is types.FunctionType]
        functions += [GapEntry._gap, _ephemeris._guards, _timeseries_scope._numeric_policy]
        functions += [fn for _, fn, _, reduction in self.vendor for fn in (fn, reduction)]
        self.function_states = [
            (fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__) for fn in functions
        ]
        self.function_states.extend(
            row[:4]
            for row in _timeseries_scope._FUNCTION_STATES
            if row[0] is _timeseries_scope._MEAN_IMPLEMENTATION
            or row[0] is _timeseries_scope._MEDIAN_IMPLEMENTATION
        )
        self.numpy_reducers = self.entry.np.nanmean, self.entry.np.nanmedian
        self.gap_states = tuple(
            (name, value, value.__code__)
            for name, value in vars(GapEntry).items()
            if type(value) is types.FunctionType
        )
        weak_owner, literal = weakref.ref(self), self.literal
        workpoint = type(self)._at_workpoint
        get_ident, context_get = threading.get_ident, _CONTEXT.get

        def helper(keep, times, starts, ends, gaps, reducer):
            owner = weak_owner()
            # Foreign/inactive forwarding precedes ANY runtime/native queries.
            if (
                owner is None
                or not owner.active
                or get_ident() != owner.owner
                or context_get() is not owner
            ):
                return literal(keep, times, starts, ends, gaps)
            return workpoint(owner, keep, times, starts, ends, gaps, reducer)

        self.helper = helper
        self.installed_code = _bind_template(
            self.preparation["template"], self.preparation["position"], helper
        )
        self.proof = dict(self.preparation["proof"])
        self.monitor_codes = (
            tuple(_codes(self.installed_code))
            + tuple(_codes(helper.__code__))
            + tuple(_codes(self.literal.__code__))
            + tuple(code for _, code, _, _ in self.own_states for code in _codes(code))
            + tuple(code for _, _, code in self.gap_states for code in _codes(code))
        )
        try:
            from ._mission_epochs import _lightkurve_epoch_formats
        except ImportError as error:
            if error.name != __package__ + "._mission_epochs":
                raise
            self.epoch_proof = None
        else:
            self.epoch_proof = _lightkurve_epoch_formats()

    def _source_guard(self, entering=False):
        try:
            return _SOURCE_GUARD_IMPL(self, entering)
        except (AttributeError, KeyError, TypeError, ValueError, OSError):
            return False

    def _source_guard_impl(self, entering=False):
        if (
            self.unsupported_reason is not None
            or sys.modules.get(__name__) is not _MODULE
            or type(self) is not _EXPECTED_CLASS
            or type(self.mean) is not bool
            or self.mean is not self._mean_config
            or not self.reduction_module._SOURCE_OK
            or not _OWN_BINDINGS_OK(self)
        ):
            return False
        if self.reduction_module.DownsamplingScope is not self.reduction_class:
            return False
        if any(
            vars(self.reduction_class).get(name) is not fn
            or fn.__code__ is not code
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kw
            for name, fn, code, defaults, kw in self.reduction_class_states
        ):
            return False
        for owner, name, value in self.own_bindings:
            if vars(owner).get(name) is not value:
                return False
        for function, code, defaults, kwdefaults in self.own_states:
            if (
                function.__code__ is not code
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not kwdefaults
            ):
                return False
        if not _preparation_valid(
            self.preparation,
            self.original,
            code=self.base_code if entering else self.installed_code,
            check_files=entering,
        ):
            return False
        if any(name in vars(self.entry) for name, _, _ in self.gap_states):
            return False
        if any(
            vars(type(self.entry)).get(name) is not fn or fn.__code__ is not code
            for name, fn, code in self.gap_states
        ):
            return False
        if sys.version_info[:3] != (3, 12, 16) or sys.implementation.name != "cpython":
            return False
        if self.original.__code__ is not (self.base_code if entering else self.installed_code):
            return False
        if vars(self.module).get("aggregate_downsample") is not self.original:
            return False
        if (
            self.original.__globals__ is not vars(self.module)
            or self.original.__defaults__ is not self.defaults
        ):
            return False
        if (
            self.original.__kwdefaults__ is not self.kwdefaults
            or type(self.kwdefaults) is not dict
            or len(self.kwdefaults) != len(self.kwitems)
            or any(type(name) is not str for name in self.kwdefaults)
            or any(
                name not in self.kwdefaults or self.kwdefaults[name] is not value
                for name, value in self.kwitems
            )
        ):
            return False
        if any(
            vars(module).get(name) is not function or function.__code__ is not code
            for module, name, function, code in self.entry.policy_functions
        ):
            return False
        for function, code, defaults, kwdefaults in self.function_states:
            expected = self.base_code if entering else self.installed_code
            if function is self.original:
                code = expected
            if (
                function.__code__ is not code
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not kwdefaults
            ):
                return False
        if (
            type(self.native) is not types.BuiltinFunctionType
            or self.native.__self__ is not self.entry.native
            or self.native.__module__ != "rastropy._native"
            or self.native.__name__ != "downsample_gap_keep"
        ):
            return False
        numeric_module, dispatcher, search, search_code = self.entry.search_state
        if (
            numeric_module.searchsorted is not dispatcher
            or dispatcher.__wrapped__ is not search
            or search.__code__ is not search_code
        ):
            return False
        if (
            self.entry.np.nanmean is not self.numpy_reducers[0]
            or self.entry.np.nanmedian is not self.numpy_reducers[1]
        ):
            return False
        if (
            self.entry.np.nanmean.__wrapped__ is not self.reduction_module._MEAN_IMPLEMENTATION
            or self.entry.np.nanmedian.__wrapped__
            is not self.reduction_module._MEDIAN_IMPLEMENTATION
            or "reduceat" in vars(self.entry.np.nanmean)
            or "reduceat" in vars(self.entry.np.nanmedian)
        ):
            return False
        if (
            type(self.entry)._gap is not self.gap_method
            or vars(self.entry.native).get("downsample_gap_keep") is not self.native
        ):
            return False
        if any(
            vars(self.module).get(name) is not value
            for name, value in self.entry.bindings.items()
            if name != "reduceat"
        ):
            return False
        if not self.entry._reduceat_admitted():
            return False
        if any(
            getattr(self.entry.np, name) is not value
            for name, value in self.entry.np_bindings.items()
        ):
            return False
        for name, function, module, reduction in self.vendor:
            if (
                vars(module).get(name) is not function
                or vars(module).get(name + "_reduceat") is not reduction
                or vars(function).get("reduceat") is not reduction
            ):
                return False
        if not self.epv._guards() or not self.reduction_module._numeric_policy():
            return False
        return not any(
            self.epv._MONITOR_GETLOCAL(tool, code)
            for tool in range(6)
            for code in self.monitor_codes
        )

    def _at_workpoint(self, keep, times, starts, ends, gaps, reducer):
        if len(self.records) >= 1024:
            self.counts["unrecorded_literal_workpoints"] += 1
            return self.literal(keep, times, starts, ends, gaps)
        label = next((label for label, function in self.reducers if reducer is function), None)
        state = {
            "record": len(self.records),
            "observation": "reached_gap_workpoint_only",
            "reducer": label or "unrecognized_callable",
            "counts": Counter(),
            "fallbacks": Counter(),
        }
        self.records.append(state)
        self.counts["reached_workpoints"] += 1
        if label is None or not _GUARD(self):
            state["fallbacks"]["callback_or_runtime_policy"] += 1
            return self.literal(keep, times, starts, ends, gaps)
        try:
            return self.gap_method(self.entry, state, keep, times, starts, ends, gaps)
        except BaseException as error:
            state["exception_type"] = type(error).__name__
            raise

    def __enter__(self):
        global _ACTIVE
        with _LOCK:
            if (
                threading.current_thread() is not threading.main_thread()
                or _ACTIVE is not None
                or self.entered
            ):
                raise ScopeError("one main-thread single-use pipeline owner required")
            install = _GUARD(self, entering=True)
            token = None
            try:
                token = _CONTEXT.set(self)
                self.token, self.owner = token, threading.get_ident()
                self.active = self.entered = True
                _ACTIVE = self
                if not install:
                    self.counts["passive_entries"] += 1
                    return self
                # Enter a genuine reducer owner while aggregate still has its
                # canonical code. An outer owner is attached, never reconfigured.
                existing_reduction = self.reduction_module._ACTIVE
                if existing_reduction is not None:
                    if (
                        type(existing_reduction) is not self.reduction_class
                        or not existing_reduction.active
                        or not existing_reduction.installed
                        or existing_reduction.owner != self.owner
                        or self.reduction_module._CONTEXT.get() is not existing_reduction
                    ):
                        raise ScopeError("genuine owning outer reduction scope required")
                    self.reduction_owner = existing_reduction
                    self.reduction_before = existing_reduction.snapshot()
                elif self.mean:
                    self.reduction_owner = self.reduction_class(default_mean=True)
                    self.reduction_before = self.reduction_owner.snapshot()
                    self.reduction_owner.__enter__()
                    self.owns_reduction = True
                existing = self.index_module._ACTIVE
                if existing is None:
                    self.index_owner = (
                        self.index_module.IndexRelabelScope()
                        if self.epoch_proof is None
                        else self.index_module.IndexRelabelScope(_epoch_proof=self.epoch_proof)
                    )
                    self.index_before = self.index_owner.snapshot()
                    self.index_owner.__enter__()
                    self.owns_index = True
                else:
                    self.index_owner = existing
                    self.index_before = existing.snapshot()
                self.original.__code__ = self.installed_code
                self.installed = True
                return self
            except BaseException:
                failure = sys.exc_info()
                if (
                    self.installed_code is not None
                    and self.original.__code__ is self.installed_code
                ):
                    self.original.__code__ = self.base_code
                for owns, child in (
                    (self.owns_index, self.index_owner),
                    (self.owns_reduction, self.reduction_owner),
                ):
                    if owns:
                        try:
                            child.__exit__(*failure)
                        except BaseException as error:
                            self.issues.append(
                                "entry cleanup: " + type(error).__name__ + ": " + str(error)
                            )
                try:
                    if token is not None:
                        _CONTEXT.reset(token)
                finally:
                    self.installed_code, self.monitor_codes = None, ()
                    self.active = self.entered = self.installed = False
                    if _ACTIVE is self:
                        _ACTIVE = None
                raise

    def __exit__(self, kind, value, traceback):
        global _ACTIVE
        with _LOCK:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise ScopeError("inactive/foreign exit")
            try:
                _CONTEXT.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise ScopeError("owning Context required") from error
            drift = self.installed and self.original.__code__ is not self.installed_code
            self.active = False
            errors = []
            try:
                if self.installed and not drift:
                    self.original.__code__ = self.base_code
                for owns, child in (
                    (self.owns_index, self.index_owner),
                    (self.owns_reduction, self.reduction_owner),
                ):
                    if owns:
                        try:
                            child.__exit__(kind, value, traceback)
                        except BaseException as error:
                            errors.append(error)
                            self.issues.append(
                                "exit cleanup: " + type(error).__name__ + ": " + str(error)
                            )
                        self.issues.extend("owned child: " + item for item in child.issues)
            finally:
                self.restored = not drift and all(
                    not owns or child.restored
                    for owns, child in (
                        (self.owns_index, self.index_owner),
                        (self.owns_reduction, self.reduction_owner),
                    )
                )
                _ACTIVE = None
                self.installed_code, self.monitor_codes = None, ()
        if drift:
            self.issues.append("Original __code__ drift; foreign code preserved")
            if kind is None:
                raise ScopeError(self.issues[-1])
        if errors and kind is None:
            raise errors[0]
        return False

    def snapshot(self):
        index_after = None if self.index_owner is None else self.index_owner.snapshot()
        before = {} if self.index_before is None else self.index_before["counts"]
        after = {} if index_after is None else index_after["counts"]
        reduction_after = None if self.reduction_owner is None else self.reduction_owner.snapshot()
        reduction = None
        if reduction_after is not None:
            reduction = {
                "route": "fresh_owner" if self.owns_reduction else "reused_owner",
                "configuration_unchanged_on_reuse": True,
                "before": self.reduction_before,
                "after": reduction_after,
                "counts_delta": _counter_delta(
                    self.reduction_before["counts"], reduction_after["counts"]
                ),
                "default_mean_counts_delta": _counter_delta(
                    self.reduction_before["default_mean_counts"],
                    reduction_after["default_mean_counts"],
                ),
            }
        return {
            "counts": dict(self.counts),
            "records": [
                {**row, "counts": dict(row["counts"]), "fallbacks": dict(row["fallbacks"])}
                for row in self.records
            ],
            "index_counts_delta": {
                key: after.get(key, 0) - before.get(key, 0) for key in set(before) | set(after)
            },
            "index": index_after,
            "active": self.active,
            "installed": self.installed,
            "restored": self.restored,
            "issues": list(self.issues),
            "unsupported_reason": self.unsupported_reason,
            "preparation": {
                "cache_hit": self.preparation_cache_hit,
                "scientific_input_or_result_cached": False,
            },
            "AST": self.proof,
            "all_attempted_aggregate_calls_counted": False,
            "mean_requested": self.mean,
            "reduction_counts_delta": {
                "default_mean_" + key: 0
                if reduction is None
                else reduction["default_mean_counts_delta"].get(source, 0)
                for key, source in (
                    ("attempts", "native_attempts"),
                    ("accepted", "accepted"),
                    ("rows", "rows"),
                    ("groups", "groups"),
                )
            },
            "reduction": reduction,
            "reduction_scope_installed_by_this_owner": bool(
                self.owns_reduction and reduction_after["installed"]
            ),
            "unknown_callback_prior_index_work_may_accelerate": True,
            "full_state_equivalence_proven": False,
        }


def accelerate_binning_pipeline(*, mean=True):
    return BinningPipelineScope(mean=mean)


def _counter_delta(before, after):
    return {key: after.get(key, 0) - before.get(key, 0) for key in set(before) | set(after)}


def _reduction_code_admitted(scope, base_code):
    """Narrow capability check used by the genuine reduction owner's guard."""
    owner = _ACTIVE
    if (
        type(owner) is not _EXPECTED_CLASS
        or not _OWN_BINDINGS_OK(owner)
        or not owner.active
        or not owner.installed
        or threading.get_ident() != owner.owner
        or _CONTEXT.get() is not owner
        or owner.base_code is not base_code
        or owner.original.__code__ is not owner.installed_code
        or owner.reduction_owner is not scope
        or owner.reduction_module._ACTIVE is not scope
        or owner.reduction_module._CONTEXT.get() is not scope
        or not scope.active
        or not scope.installed
        or scope.owner != owner.owner
    ):
        return False
    return _GUARD(owner) is True


def _own_bindings_ok(owner):
    if sys.modules.get(__name__) is not _MODULE:
        return False
    if any(vars(target).get(name) is not value for target, name, value in owner.own_bindings):
        return False
    if any(
        name in vars(owner)
        for target, name, value in owner.own_bindings
        if target is _EXPECTED_CLASS and type(value) is types.FunctionType
    ):
        return False
    return all(
        fn.__code__ is code and fn.__defaults__ is defaults and fn.__kwdefaults__ is kw
        for fn, code, defaults, kw in owner.own_states
    )


_MODULE = sys.modules[__name__]
_EXPECTED_CLASS = BinningPipelineScope
_OWN_BINDINGS = tuple(
    (owner, name, value)
    for owner in (_MODULE, BinningPipelineScope)
    for name, value in tuple(vars(owner).items())
    if (type(value) is types.FunctionType and value.__module__ == __name__)
    or (owner is _MODULE and value is BinningPipelineScope)
)
_OWN_STATES = tuple(
    (value, value.__code__, value.__defaults__, value.__kwdefaults__)
    for _, _, value in _OWN_BINDINGS
    if type(value) is types.FunctionType
)

_PREPARE = BinningPipelineScope._prepare
_GUARD = BinningPipelineScope._source_guard
_SOURCE_GUARD_IMPL = BinningPipelineScope._source_guard_impl
_OWN_BINDINGS_OK = _own_bindings_ok

_REDUCTION_CODE_ADMITTED = _reduction_code_admitted
