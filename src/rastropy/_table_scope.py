"""Explicit, reversible original-Astropy table acceleration. No import-time patch."""

import ast
import functools
import importlib
import inspect
import sys
import threading
import types
from contextvars import ContextVar
from pathlib import Path

_ACTIVE = None
_CONTEXT = ContextVar("original_table_group08_scope", default=None)
_INSTALL_LOCK = threading.Lock()
_MISSING = object()


def _codes(code):
    yield code
    for value in code.co_consts:
        if isinstance(value, types.CodeType):
            yield from _codes(value)


def _expect_function(value, module, qualified_name):
    if (
        type(value) is not types.FunctionType
        or type(value.__module__) is not str
        or value.__module__ != module
        or value.__code__.co_qualname != qualified_name
    ):
        raise RuntimeError("noncanonical original/helper binding or code")


@functools.lru_cache(maxsize=12)
def _source_descriptors(filename, data):
    """Memoize only pure source parsing. Read the installed bytes each entry.

    A path, timestamp or live method identity alone cannot authorize an old
    parse. Every binding, code object and default is still compared anew.
    """
    code = compile(data, filename, "exec")
    defaults = {}
    for node in ast.walk(ast.parse(data)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            line = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            try:
                positional = tuple(ast.literal_eval(n) for n in node.args.defaults) or None
                keyword = {
                    a.arg: ast.literal_eval(d)
                    for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults)
                    if d is not None
                } or None
            except (ValueError, TypeError):
                continue
            defaults[node.name, line] = (_literal_state(positional), _literal_state(keyword))
    codes = {(c.co_name, c.co_firstlineno): c for c in _codes(code)}
    return types.MappingProxyType(codes), types.MappingProxyType(defaults)


def _canonical(value, sources):
    """Require ordinary functions/descriptors matching their installed sources.

    Version and descriptor admission is portable, not a wheel-signature proof.
    The installed source files/global runtime are assumed ordinarily immutable.
    """
    if type(value) is property:
        for function in (value.fget, value.fset, value.fdel):
            if function is not None:
                _canonical(function, sources)
        return
    if type(value) is not types.FunctionType:
        raise RuntimeError("noncanonical original/helper descriptor")
    module = sys.modules.get(value.__module__)
    if module is None or value.__globals__ is not vars(module):
        raise RuntimeError("noncanonical function globals")
    if module not in sources:
        path = Path(module.__file__)
        data = path.read_bytes()
        sources[module] = _source_descriptors(str(path), data)
    codes, defaults = sources[module]
    key = value.__code__.co_name, value.__code__.co_firstlineno
    if value.__code__ != codes.get(key):
        raise RuntimeError("noncanonical original/helper code")
    if (_literal_state(value.__defaults__), _literal_state(value.__kwdefaults__)) != defaults.get(
        key
    ):
        raise RuntimeError("noncanonical original/helper defaults")


def _literal_state(value, depth=0):
    if depth > 16:
        raise RuntimeError("custom helper defaults")
    if type(value) in (type(None), bool, int, float, complex, str, bytes):
        return type(value).__name__, value
    if type(value) in (tuple, list):
        return type(value).__name__, tuple(_literal_state(v, depth + 1) for v in value)
    if type(value) is dict:
        return "dict", tuple(
            (_literal_state(k, depth + 1), _literal_state(v, depth + 1)) for k, v in value.items()
        )
    raise RuntimeError("custom helper defaults")


def _function_state(value):
    if type(value) is types.FunctionType:
        return (
            id(value.__code__),
            value.__code__,
            id(value.__defaults__),
            _literal_state(value.__defaults__),
            id(value.__kwdefaults__),
            _literal_state(value.__kwdefaults__),
        )
    if type(value) is property:
        return tuple(_function_state(v) for v in (value.fget, value.fset, value.fdel))
    return None


@functools.lru_cache(maxsize=4)
def _guard_declarations(data):
    """Only source-derived immutable values can be shared between scopes."""
    names = {
        "_BATCHED_NAN",
        "_DEFAULT_ERRORS",
        "_MIN_GROUPS",
        "_MAX_GROUP_ROWS",
        "_F32_REFERENCE_NUMPY",
        "_F32_REFERENCE_BUFFER",
    }
    expected = {}
    functions = None
    for node in ast.parse(data).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in names:
                    expected[target.id] = _literal_state(ast.literal_eval(node.value))
                if isinstance(target, ast.Name) and target.id == "_FUNCTIONS":
                    functions = []
                    if not isinstance(node.value, ast.Tuple):
                        raise RuntimeError("segmented function guard drift")
                    for pair in node.value.elts:
                        if not isinstance(pair, ast.Tuple) or len(pair.elts) != 2:
                            raise RuntimeError("segmented function guard drift")
                        function, label = pair.elts
                        if not isinstance(function, ast.Attribute):
                            raise RuntimeError("segmented function guard drift")
                        owner = function.value
                        masked = isinstance(owner, ast.Attribute) and owner.attr == "ma"
                        root = owner.value if masked else owner
                        if not isinstance(root, ast.Name) or root.id != "np":
                            raise RuntimeError("segmented function guard drift")
                        name = ast.literal_eval(label)
                        if type(name) is not str:
                            raise RuntimeError("segmented function guard drift")
                        functions.append((masked, function.attr, name))
    if set(expected) != names:
        raise RuntimeError("segmented guard literal drift")
    if functions is None:
        raise RuntimeError("segmented function guard drift")
    return tuple(expected.items()), tuple(functions)


def _guard_literals(module):
    """Re-read source bytes and compare every live binding on each entry."""
    expected, functions = _guard_declarations(Path(module.__file__).read_bytes())
    if any(_literal_state(vars(module).get(name, _MISSING)) != state for name, state in expected):
        raise RuntimeError("segmented guard literal drift")
    actual = vars(module).get("_FUNCTIONS")
    if type(actual) is not tuple or len(actual) != len(functions):
        raise RuntimeError("segmented function guard drift")
    numpy_functions = {}
    for pair, (masked, name, label) in zip(actual, functions):
        function = getattr(module.np.ma if masked else module.np, name)
        if (
            type(pair) is not tuple
            or len(pair) != 2
            or pair[0] is not function
            or type(pair[1]) is not str
            or pair[1] != label
        ):
            raise RuntimeError("segmented function guard drift")
        numpy_functions[masked, name] = function
    return numpy_functions


def _main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("main-thread-owned scope required")


class _TableAccelerationScope:
    """Temporarily route original Table/QTable calls into installed grouping guards.

    Table.group_by is replaced. Original groups properties and all classes,
    registries, sorting helpers and global module aliases stay as-is.
    TableGroups and ColumnGroups aggregation are separate explicit options.
    File admission is outside calls; owner guards/counter/restoration are inside scope.
    Background and late-alias calls delegate directly to the captured original.
    """

    def __init__(self, *, aggregate=False, columns=False):
        if type(aggregate) is not bool:
            raise TypeError("aggregate must be an explicit bool")
        if type(columns) is not bool:
            raise TypeError("columns must be an explicit bool")
        self._columns_enabled = columns
        self._aggregate_enabled = aggregate
        self.aggregate_calls = 0
        self.column_calls = 0
        self.entered = False
        self.active = False
        self.calls = 0
        self.core_calls = 0  # not native evidence; capture_dispatch supplies that
        self.restored = False
        self.issues = []

    @property
    def aggregate_enabled(self):
        return self._aggregate_enabled

    @property
    def columns_enabled(self):
        return self._columns_enabled

    def __enter__(self):
        _main_thread()
        if self.entered or _ACTIVE is not None:
            raise RuntimeError("nested/reused original-grouping scope refused")
        with _INSTALL_LOCK:
            return self._enter()

    def _enter(self):
        global _ACTIVE
        if self.entered or _ACTIVE is not None:
            raise RuntimeError("nested/reused original-grouping scope refused")
        self.at = importlib.import_module("astropy.table")
        self.at_core = importlib.import_module("astropy.table.table")
        self.groups = importlib.import_module("astropy.table.groups")
        self.rt = importlib.import_module("rastropy.table")
        self.grouped = importlib.import_module("rastropy.table.grouped")
        self.original_aggregate = self.groups.TableGroups.__dict__["aggregate"]
        if self.columns_enabled:
            self.column_groups = self.groups.ColumnGroups
            self.original_column = self.column_groups.__dict__["aggregate"]
            _expect_function(self.original_column, "astropy.table.groups", "ColumnGroups.aggregate")
        self.native = importlib.import_module("rastropy._native")
        astropy = importlib.import_module("astropy")
        if type(astropy.__version__) is not str or astropy.__version__ != "7.2.4":
            raise RuntimeError("accelerate_tables requires source-audited Astropy7.2.4")
        self.astropy = astropy
        self.Table, self.QTable = self.at.Table, self.at.QTable
        self.original = self.Table.__dict__["group_by"]
        self.group_property = self.Table.__dict__["groups"]
        self.q_owned_method = self.QTable.__dict__.get("group_by", _MISSING)
        self.q_owned_property = self.QTable.__dict__.get("groups", _MISSING)
        if (
            type(self.original) is not types.FunctionType
            or type(self.group_property) is not property
            or type(self.group_property.fget) is not types.FunctionType
            or self.group_property.fset is not None
            or self.group_property.fdel is not None
            or type(self.original_aggregate) is not types.FunctionType
        ):
            raise RuntimeError("noncanonical original class/descriptors")
        if (
            self.Table.__module__ != "astropy.table.table"
            or self.QTable.__module__ != "astropy.table.table"
            or self.Table.__qualname__ != "Table"
            or self.QTable.__qualname__ != "QTable"
            or self.original.__module__ != "astropy.table.table"
            or self.original.__code__.co_qualname != "Table.group_by"
            or self.group_property.fget.__module__ != "astropy.table.table"
            or self.group_property.fget.__code__.co_qualname != "Table.groups"
            or self.original_aggregate.__module__ != "astropy.table.groups"
            or self.original_aggregate.__code__.co_qualname != "TableGroups.aggregate"
        ):
            raise RuntimeError("noncanonical original class/descriptors")
        if (
            self.q_owned_method is not _MISSING
            or self.q_owned_property is not _MISSING
            or self.rt._REFERENCE_GROUP_BY is not self.original
            or self.rt._REFERENCE_TABLE is not self.Table
            or self.rt._REFERENCE_QTABLE is not self.QTable
            or self.rt._TableGroups is not self.groups.TableGroups
            or self.rt._native is not self.native
            or self.rt._MIN_GROUP_ROWS != 4096
        ):
            raise RuntimeError("original class/descriptors or helper bindings already differ")
        self.helper_bindings = {
            name: getattr(self.rt, name)
            for name in (
                "_group_by",
                "_group_by_native",
                "_direct_plan",
                "_direct_group",
                "_dense_order",
                "_supported_table",
                "_uncached_row_count",
                "_integer_group_keys",
                "_single_key",
                "_native_keys",
                "_encoded_group_keys",
                "acceleration_enabled",
                "record_dispatch",
                "_REFERENCE_GROUP_BY",
                "_REFERENCE_TABLE",
                "_REFERENCE_QTABLE",
                "_TableGroups",
                "_native",
            )
        }
        self.native_bindings = {
            name: getattr(self.native, name)
            for name in (
                "table_group_indices",
                "table_group_indices_multi",
                "table_group_runs",
                "table_gather_runs",
            )
        }
        self.reference_group_bindings = {
            name: getattr(self.groups, name)
            for name in ("TableGroups", "table_group_by", "_table_group_by")
        }
        self.default_errors = self.grouped._DEFAULT_ERRORS.copy()
        self.aggregate_helpers = {
            name: getattr(self.grouped, name)
            for name in (
                "_aggregate",
                "_aggregate_column",
                "_partition",
                "_checked_partition",
                "_reduce_column",
                "_result_column",
                "_sigma_operation",
                "_biweight_operation",
                "_biweight",
                "_sigma_reduce",
                "_SIGMA_METHODS",
                "_SIGMA_CLASSES",
                "_SIGMA_DEFAULTS",
                "_NAN_STATS",
                "_mad_operation",
                "_MAD_CALLBACKS",
                "_mask_bytes",
                "_masked_batches",
                "_missing_reduction",
                "_metadata_safe",
                "_plain_metadata",
                "_FUNCTIONS",
                "_EXTREMA",
                "_BATCHED_NAN",
                "_DEFAULT_ERRORS",
                "_MIN_GROUPS",
                "_MAX_GROUP_ROWS",
                "_F32_REFERENCE_NUMPY",
                "_F32_REFERENCE_BUFFER",
                "_native",
                "acceleration_enabled",
                "record_dispatch",
                "TableGroups",
            )
        }
        self.numpy_module = importlib.import_module("numpy")
        if self.grouped.np is not self.numpy_module or self.rt.np is not self.numpy_module:
            raise RuntimeError("numpy module helper drift")
        self.numpy_functions = _guard_literals(self.grouped)
        if self.grouped._native is not self.native:
            raise RuntimeError("segmented native helper drift")
        self.native_bindings.update(
            {
                name: getattr(self.native, name)
                for name in (
                    "segmented_reduce",
                    "segmented_reduce_f32",
                    "segmented_masked_reduce",
                    "segmented_nan_reduce_f32",
                    "segmented_nan_reduce_f64",
                    "segmented_sigma_f32",
                    "segmented_sigma_f64",
                    "segmented_biweight",
                )
            }
        )
        self.reference_descriptors = {
            "Table.group_by": self.original,
            "Table.groups": self.group_property,
            "TableGroups.aggregate": self.original_aggregate,
        }
        if self.columns_enabled:
            self.reference_descriptors["ColumnGroups.aggregate"] = self.original_column
        for name, value in self.helper_bindings.items():
            if name.startswith("_REFERENCE_") or name in ("_native", "_TableGroups"):
                continue
            module = (
                "rastropy._config"
                if name in ("acceleration_enabled", "record_dispatch")
                else "rastropy.table"
            )
            _expect_function(value, module, name)
        for name in (
            "_aggregate",
            "_aggregate_column",
            "_partition",
            "_checked_partition",
            "_reduce_column",
            "_result_column",
            "_sigma_operation",
            "_biweight_operation",
            "_sigma_reduce",
            "_mad_operation",
            "_mask_bytes",
            "_masked_batches",
            "_missing_reduction",
            "_metadata_safe",
            "_plain_metadata",
        ):
            _expect_function(self.aggregate_helpers[name], "rastropy.table.grouped", name)
        for name in ("acceleration_enabled", "record_dispatch"):
            _expect_function(self.aggregate_helpers[name], "rastropy._config", name)
        for name, value in self.reference_group_bindings.items():
            if name != "TableGroups":
                _expect_function(value, "astropy.table.groups", name)
        sources = {}
        self.python_states = []
        for value in (
            *self.reference_descriptors.values(),
            *self.helper_bindings.values(),
            *self.aggregate_helpers.values(),
            *self.reference_group_bindings.values(),
        ):
            if type(value) in (types.FunctionType, property):
                _canonical(value, sources)
                self.python_states.append((value, _function_state(value)))
        for name, value in self.native_bindings.items():
            if type(value) is not types.BuiltinFunctionType or value.__name__ != name:
                raise RuntimeError("noncanonical native binding")
        self.owner = threading.current_thread()
        scope = self

        @functools.wraps(self.original)
        def group_by(*args, **kwargs):
            # Ordinary notebook/background threads and saved late aliases use
            # captured original math; only the main-thread owner enters Rust.
            if (
                not scope.active
                or threading.current_thread() is not scope.owner
                or _CONTEXT.get() is not scope
            ):
                return scope.original(*args, **kwargs)
            scope._check()
            scope.calls += 1
            # Invalid/uncommon call forms bind to the captured original function,
            # retaining its actual Python argument failures. No guessed signature.
            if len(args) == 2 and not kwargs:
                table, keys = args
            elif len(args) == 1 and set(kwargs) == {"keys"}:
                table, keys = args[0], kwargs["keys"]
            else:
                return scope.original(*args, **kwargs)
            if type(table) not in (scope.Table, scope.QTable):
                return scope.original(*args, **kwargs)
            scope.core_calls += 1
            # Existing guards, snapshots, sorting and reference construction.
            # No local copied sorter or NativeTableGroups aggregate conversion.
            return scope.helper_bindings["_group_by"](table, keys)

        self.wrapper = group_by

        @functools.wraps(self.original_aggregate)
        def aggregate(*args, **kwargs):
            if (
                not scope.active
                or threading.current_thread() is not scope.owner
                or _CONTEXT.get() is not scope
            ):
                return scope.original_aggregate(*args, **kwargs)
            scope._check()
            scope.aggregate_calls += 1
            if len(args) == 2 and not kwargs:
                groups, func = args
            elif len(args) == 1 and set(kwargs) == {"func"}:
                groups, func = args[0], kwargs["func"]
            else:
                return scope.original_aggregate(*args, **kwargs)
            if type(groups) is not scope.groups.TableGroups:
                return scope.original_aggregate(groups, func)
            return scope.aggregate_helpers["_aggregate"](
                groups,
                func,
                scope.original_aggregate.__get__(groups, type(groups)),
                (scope.Table, scope.QTable),
            )

        self.aggregate_wrapper = aggregate
        self.wrapper_states = (
            (self.wrapper, _function_state(self.wrapper)),
            (self.aggregate_wrapper, _function_state(self.aggregate_wrapper)),
        )
        if self.columns_enabled:

            @functools.wraps(self.original_column)
            def column_aggregate(*args, **kwargs):
                if (
                    not scope.active
                    or threading.current_thread() is not scope.owner
                    or _CONTEXT.get() is not scope
                ):
                    return scope.original_column(*args, **kwargs)
                scope._check()
                scope.column_calls += 1
                if len(args) == 2 and not kwargs:
                    groups, func = args
                elif len(args) == 1 and set(kwargs) == {"func"}:
                    groups, func = args[0], kwargs["func"]
                else:
                    return scope.original_column(*args, **kwargs)
                if type(groups) is not scope.column_groups:
                    return scope.original_column(groups, func)
                return scope.aggregate_helpers["_aggregate_column"](
                    groups,
                    func,
                    scope.original_column.__get__(groups, type(groups)),
                    (scope.Table, scope.QTable, scope.rt.Table, scope.rt.QTable),
                )

            self.column_wrapper = column_aggregate
            self.wrapper_states += ((column_aggregate, _function_state(column_aggregate)),)
        self.entered = True
        self.active = True
        self.context_token = _CONTEXT.set(self)
        _ACTIVE = self
        try:
            self.Table.group_by = self.wrapper
            if self.aggregate_enabled:
                self.groups.TableGroups.aggregate = self.aggregate_wrapper
            if self.columns_enabled:
                self.column_groups.aggregate = self.column_wrapper
            self._check()
        except BaseException:
            self.active = False
            if self.columns_enabled:
                self.column_groups.aggregate = self.original_column
            if self.aggregate_enabled:
                self.groups.TableGroups.aggregate = self.original_aggregate
            self.Table.group_by = self.original
            _CONTEXT.reset(self.context_token)
            _ACTIVE = None
            raise
        return self

    def _check(self, *, require_context=True):
        _main_thread()
        if (
            self.grouped.np is not self.numpy_module
            or self.rt.np is not self.numpy_module
            or any(
                getattr(self.numpy_module.ma if masked else self.numpy_module, name) is not function
                for (masked, name), function in self.numpy_functions.items()
            )
        ):
            raise RuntimeError("numpy function/helper drift")
        if (
            _ACTIVE is not self
            or (require_context and _CONTEXT.get() is not self)
            or self.Table.__dict__["group_by"] is not self.wrapper
            or self.Table.__dict__["groups"] is not self.group_property
            or inspect.getattr_static(self.QTable, "group_by") is not self.wrapper
            or inspect.getattr_static(self.QTable, "groups") is not self.group_property
            or self.QTable.__dict__.get("group_by", _MISSING) is not self.q_owned_method
            or self.QTable.__dict__.get("groups", _MISSING) is not self.q_owned_property
            or self.at.Table is not self.Table
            or self.at.QTable is not self.QTable
            or self.at_core.Table is not self.Table
            or self.at_core.QTable is not self.QTable
            or self.rt._MIN_GROUP_ROWS != 4096
            or self.groups.TableGroups.__dict__["aggregate"]
            is not (self.aggregate_wrapper if self.aggregate_enabled else self.original_aggregate)
            or (
                self.columns_enabled
                and (
                    self.groups.ColumnGroups is not self.column_groups
                    or self.column_groups.__dict__.get("aggregate") is not self.column_wrapper
                )
            )
        ):
            raise RuntimeError("original-class scope descriptor/threshold drift")
        if self.grouped._DEFAULT_ERRORS != self.default_errors:
            raise RuntimeError("segmented error-policy guard drift")
        if self.astropy.__version__ != "7.2.4":
            raise RuntimeError("Astropy version drift")
        if any(
            _function_state(value) != state
            for value, state in (*self.python_states, *self.wrapper_states)
        ):
            raise RuntimeError("production/reference helper code or defaults drift")
        if any(getattr(self.rt, name) is not value for name, value in self.helper_bindings.items()):
            raise RuntimeError("production grouping helper drift")
        if any(
            getattr(self.native, name) is not value for name, value in self.native_bindings.items()
        ):
            raise RuntimeError("native grouping binding drift")
        if any(
            getattr(self.grouped, name) is not value
            for name, value in self.aggregate_helpers.items()
        ):
            raise RuntimeError("segmented reduction helper drift")
        if any(
            getattr(self.groups, name) is not value
            for name, value in self.reference_group_bindings.items()
        ):
            raise RuntimeError("reference grouping helper drift")

    def __exit__(self, exc_type, exc, traceback):
        _main_thread()
        with _INSTALL_LOCK:
            return self._exit(exc_type, exc, traceback)

    def _exit(self, exc_type, exc, traceback):
        global _ACTIVE
        if not self.active:
            raise RuntimeError("original-grouping scope is not active")
        # A token belongs to its entering Context, even if a copied Context
        # contains the same scope marker. Validate/reset before changing any
        # shared descriptors or active-state fields. A rejected foreign exit
        # leaves the owning scope intact and able to finish normally.
        try:
            _CONTEXT.reset(self.context_token)
        except (ValueError, RuntimeError) as error:
            raise RuntimeError("scope must exit in its entering context") from error
        problem = None
        try:
            self._check(require_context=False)
        except BaseException as error:
            problem = error
            self.issues.append(type(error).__name__ + ": " + str(error))
        finally:
            # Restore only the binding this scope owns, including on body error
            # or target drift. Never write back arbitrary third-party globals.
            self.active = False
            if self.columns_enabled:
                self.column_groups.aggregate = self.original_column
            if self.aggregate_enabled:
                self.groups.TableGroups.aggregate = self.original_aggregate
            self.Table.group_by = self.original
            self.restored = (
                self.Table.__dict__["group_by"] is self.original
                and (
                    not self.aggregate_enabled
                    or self.groups.TableGroups.__dict__["aggregate"] is self.original_aggregate
                )
                and (
                    not self.columns_enabled
                    or self.column_groups.__dict__["aggregate"] is self.original_column
                )
            )
            _ACTIVE = None
        if not self.restored:
            raise RuntimeError("original Table.group_by restoration failed")
        if problem is not None and exc is None:
            raise problem
        # A body exception retains priority; drift remains explicit in issues.
        return False


def accelerate_tables(*, aggregate=False, columns=False):
    """Temporarily accelerate existing original Astropy Table/QTable objects.

    Grouping is enabled. ``aggregate=True`` enables guarded table group reducers.
    ``columns=True`` enables selected ColumnGroups callbacks, including
    sigma_clipped_stats and standard and robust scatter on MaskedColumn.
    Requires Astropy7.2.4 and enter/exit on the same main thread and Context.
    Original classes/groups properties stay intact. No global patch is installed
    until entry, and exit restores owned methods even after body errors/drift.
    Background/pre-existing task contexts use captured original methods. Tasks
    created inside inherit the scope until exit. Pre-bound original aliases and
    direct private calls are not rerouted. Nested/reused scopes are rejected.

    The temporary method identity and traceback differences are observable;
    this is an explicit global-binding adaptation, not transparent monkeypatch
    or full Python-state equivalence. Use capture_dispatch for actual backend
    evidence and use_backend('astropy') to keep reference numerical routing.
    """
    return _TableAccelerationScope(aggregate=aggregate, columns=columns)
