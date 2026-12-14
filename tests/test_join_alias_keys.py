"""Bounded Astropy different-name-key join oracles; no earlier tests edited."""

import warnings
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from astropy import table as reference
from astropy import units as u
from astropy.table.column import ColumnInfo
from rastropy_test_identity import (
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)
from test_multikey_join import assert_table

import rastropy
from rastropy import capture_dispatch
from rastropy import table as fast

assert Path(rastropy.__file__).resolve().parent == PACKAGE_ROOT
assert Path(fast.__file__).resolve() == PACKAGE_ROOT / "table/__init__.py"
MARKER = "__astropy_table_keep_order_sort_index__"
CURRENT = None


class Probe:
    def __init__(self, owner, label, state, fail=False):
        self.owner, self.label, self.state, self.fail = owner, label, state, fail

    def __deepcopy__(self, memo):
        record = {
            "event": "metadata-copy",
            "label": self.label,
            "phase": self.state["phase"],
            "marker": MARKER in self.owner.colnames,
            "columns": tuple(self.owner.colnames),
        }
        self.state["events"].append(record)
        if self.fail:
            raise RuntimeError("key-alias metadata failure: " + self.label)
        return record.copy()

    def __repr__(self):
        return f"Probe({self.label!r}, fail={self.fail!r})"

    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return (self.label, self.fail, tuple(self.owner.colnames)) == (
            other.label,
            other.fail,
            tuple(other.owner.colnames),
        )


class CustomTable(reference.Table):
    pass


class CustomInfo(ColumnInfo):
    def __getattribute__(self, name):
        if CURRENT is not None:
            CURRENT["events"].append(
                {
                    "event": "info-get",
                    "name": name,
                    "before_reference": not CURRENT["reference_entered"],
                }
            )
        return object.__getattribute__(self, name)


class NameSubclass(str):
    pass


def metadata(value):
    if type(value) is Probe:
        return ("Probe", value.label, value.fail)
    if type(value) is dict:
        return [(key, metadata(item)) for key, item in value.items()]
    if type(value) in (tuple, list):
        return [metadata(item) for item in value]
    return value


def snapshot(table):
    result = []
    for name, column in table.columns.items():
        result.append(
            (
                name,
                type(column),
                column.dtype.str,
                column.shape,
                np.ndarray.tobytes(column),
                column.mask.tobytes() if isinstance(column, reference.MaskedColumn) else None,
                column.unit,
                metadata(column.info.meta),
            )
        )
    return (type(table), tuple(result), metadata(table.meta))


def aliases(output, left, right):
    result = []
    for name, column in output.columns.items():
        for side, table in (("left", left), ("right", right)):
            for original_name, original in table.columns.items():
                result.append(
                    (
                        name,
                        side,
                        original_name,
                        bool(np.shares_memory(np.asarray(column), np.asarray(original))),
                    )
                )
    for key, value in output.meta.items():
        for side, table in (("left", left), ("right", right)):
            if key in table.meta:
                result.append(("table-meta", key, side, value is table.meta[key]))
    return result


def exception_chain(error):
    result, seen = [], set()
    while error is not None:
        assert id(error) not in seen
        seen.add(id(error))
        relation = (
            "cause"
            if error.__cause__ is not None
            else "context"
            if error.__context__ is not None
            else None
        )
        result.append((type(error), str(error), error.__suppress_context__, relation))
        error = error.__cause__ if error.__cause__ is not None else error.__context__
    return result


def values(ids, dtype, last):
    dtype = np.dtype(dtype)
    if dtype.kind == "b":
        return (ids % 2).astype(dtype)
    if last:
        if dtype.kind == "u" and dtype.itemsize == 8:
            specials = (0, (1 << 64) - 1, 1 << 63, (1 << 53) + 1)
            return np.array(
                [specials[int(x)] if x < 4 else (1 << 64) - 1 - int(x) for x in ids], dtype=dtype
            )
        if dtype.kind == "i" and dtype.itemsize == 8:
            specials = (-(1 << 63), (1 << 63) - 1, (1 << 53) + 1, -((1 << 53) + 1))
            return np.array(
                [specials[int(x)] if x < 4 else -(1 << 63) + int(x) for x in ids], dtype=dtype
            )
        return np.array([int(np.iinfo(dtype).min) + int(x) for x in ids], dtype=dtype)
    return (ids % 11).astype(dtype)


def fixture(
    schema=("?", "u8"),
    *,
    size=8,
    storage="plain",
    shared=False,
    duplicates=False,
    probe_scope=None,
    probe_fail=False,
    variant=None,
):
    state = {"phase": "setup", "events": [], "reference_entered": False}
    rng = np.random.default_rng(602 + len(schema))
    ids = [
        rng.permutation(np.arange(size)),
        rng.permutation(np.arange(size // 2, size + size // 2)),
    ]
    tables = []
    for side, source_ids in zip(("left", "right"), ids, strict=True):
        columns = []
        for i, dtype in enumerate(schema):
            data = values(source_ids, dtype, i == len(schema) - 1)
            if storage == "endian" and data.dtype.itemsize > 1 and side == "right":
                data = data.astype(data.dtype.newbyteorder(">"))
            elif storage == "strided":
                backing = np.empty(len(data) * 2, dtype=data.dtype)
                backing[::2] = data
                data = backing[::2]
            elif storage == "unaligned" and data.dtype.itemsize > 1:
                backing = np.empty(data.nbytes + 1, dtype=np.uint8)
                temp = np.ndarray(data.shape, dtype=data.dtype, buffer=backing, offset=1)
                temp[:] = data
                data = temp
            column = reference.Column(
                data, name=("L" if side == "left" else "R") + str(i), copy=False
            )
            column.unit = u.m if side == "left" else u.cm
            columns.append(column)
        bits = np.resize(np.array([0, 0x80000000, 0x7FC01234, 0x3F800001], dtype="u4"), size * 2)
        columns.append(
            reference.MaskedColumn(
                bits.view("f4").reshape(size, 2),
                name="flux",
                mask=np.indices((size, 2)).sum(axis=0) % 7 == 0,
                fill_value=np.float32(-77),
                unit=u.Jy,
            )
        )
        columns.append(reference.Column(source_ids.astype("i4"), name=side + "_row"))
        cls = (
            fast.QTable
            if variant == "qtable"
            else CustomTable
            if variant == "custom_table"
            else reference.Table
        )
        table = cls(columns, copy=False, meta={side: {"origin": side}})
        for col in table.columns.values():
            _ = col.info
            _ = col.info.meta
        tables.append(table)
    left, right = tables
    if shared:
        for i in range(len(schema)):
            left["R" + str(i)] = left["L" + str(i)]
        left["right_row"] = left["left_row"]
        right = left
    if duplicates:
        # One shared row-key value on each side is repeated. Even in the worst
        # case8×8 remains bounded64; original payloads stay distinct.
        for table, prefix in ((left, "L"), (right, "R")):
            for i in range(len(schema)):
                table[prefix + str(i)][-1] = table[prefix + str(i)][0]
    if variant == "custom_info":
        left["L0"].info.__class__ = CustomInfo
    if variant == "masked_key":
        left.replace_column("L0", reference.MaskedColumn(left["L0"], mask=np.arange(size) == 0))
    if variant == "mismatched_dtype":
        right.replace_column("R0", reference.Column(np.arange(size, dtype="f8"), name="R0"))
    if variant == "marker_collision":
        left[MARKER] = np.arange(size) + 100
    if probe_scope is not None:
        side, location = probe_scope.split("_")
        table = left if side == "left" else right
        probe = Probe(table, probe_scope, state, probe_fail)
        target = (
            table.meta
            if location == "table"
            else table[
                ("L0" if side == "left" else "R0") if location == "key" else "flux"
            ].info.meta
        )
        target["probe"] = probe
    state["events"].clear()
    state["phase"] = "operation"
    return left, right, state


def names(schema, container="list"):
    left = ["L" + str(i) for i in range(len(schema))]
    right = ["R" + str(i) for i in range(len(schema))]
    if container == "str":
        assert len(schema) == 1
        return left[0], right[0]
    if container == "tuple":
        return tuple(left), tuple(right)
    return left, right


def assert_bound(left, right, options, native):
    assert max(len(left), len(right)) <= 4096
    if not native or max(len(left), len(right)) <= 16:
        assert len(left) * len(right) <= 256 or native
        return
    lk, rk = options["keys_left"], options["keys_right"]
    lk, rk = [lk] if type(lk) is str else list(lk), [rk] if type(rk) is str else list(rk)
    assert 1 <= len(lk) == len(rk) <= 8 and len(set(lk)) == len(lk) and len(set(rk)) == len(rk)
    lc = Counter(zip(*(np.asarray(left[k]).tolist() for k in lk), strict=True))
    rc = Counter(zip(*(np.asarray(right[k]).tolist() for k in rk), strict=True))
    assert len(lc) == len(left) and len(rc) == len(right)
    match = sum(n * rc.get(key, 0) for key, n in lc.items())
    assert match + sum(n for k, n in lc.items() if k not in rc) + sum(
        n for k, n in rc.items() if k not in lc
    ) <= len(left) + len(right)


def compare(monkeypatch, factory, options, backend="rust", *, lower=True, helper_fault=None):
    global CURRENT
    if lower:
        monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    original_helper = fast._operations._join_keys_left_right
    original_merge = fast._operations._merge_table_meta
    original_public = fast._REFERENCE_JOIN

    def helper(*args, **kwargs):
        state = CURRENT
        state["events"].append(
            {
                "event": "helper-enter",
                "left_marker": MARKER in args[0].colnames,
                "right_marker": MARKER in args[1].colnames,
            }
        )
        state["phase"] = "prepare"
        if helper_fault == "before":
            raise RuntimeError("injected alias helper failure")
        result = original_helper(*args, **kwargs)
        if helper_fault == "after":
            raise RuntimeError("injected post-preparation alias failure")
        state["phase"] = "construct"
        return result

    def merge(*args, **kwargs):
        CURRENT["phase"] = "table-merge"
        CURRENT["events"].append(
            {"event": "table-merge", "markers": tuple(MARKER in t.colnames for t in args[1])}
        )
        return original_merge(*args, **kwargs)

    def delegated(*args, **kwargs):
        assert not any(e["event"] == "info-get" for e in CURRENT["events"])
        CURRENT["reference_entered"] = True
        return original_public(*args, **kwargs)

    monkeypatch.setattr(fast._operations, "_join_keys_left_right", helper)
    monkeypatch.setattr(fast._operations, "_merge_table_meta", merge)
    monkeypatch.setattr(fast, "_REFERENCE_JOIN", delegated)

    def run(candidate):
        global CURRENT
        left, right, state = factory()
        CURRENT = state
        opts = options(left, right) if callable(options) else dict(options)
        assert_bound(left, right, opts, backend == "rust")
        before = (snapshot(left), snapshot(right))
        original_columns = [dict(table.columns) for table in (left, right)]
        state["events"].clear()
        state["reference_entered"] = not candidate
        with capture_dispatch() as dispatch, warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                out = (fast.join if candidate else reference.join)(left, right, **opts)
            except Exception as error:
                out, failure = None, (type(error), str(error))
                chain = exception_chain(error)
            else:
                failure = None
                chain = []
        events = list(state["events"])
        after = (snapshot(left), snapshot(right))
        column_identities = [
            tuple(
                (name, table[name] is column)
                for name, column in old.items()
                if name in table.colnames
            )
            for table, old in zip((left, right), original_columns, strict=True)
        ]
        return {
            "output": out,
            "failure": failure,
            "exception_chain": chain,
            "warnings": [(w.category, str(w.message)) for w in caught],
            "events": events,
            "before": before,
            "after": after,
            "columns_same": column_identities,
            "shared_inputs": left is right,
            "aliases": aliases(out, left, right) if out is not None else None,
            "dispatch": dispatch,
        }

    expected, actual = run(False), run(True)
    CURRENT = None
    assert actual["failure"] == expected["failure"]
    assert actual["exception_chain"] == expected["exception_chain"]
    for field in ("warnings", "events", "after", "columns_same", "shared_inputs", "aliases"):
        assert actual[field] == expected[field], field
    if expected["output"] is not None:
        assert_table(actual["output"], expected["output"])
    routes = {key[1] for key in actual["dispatch"] if key[0] == "table.join"}
    if backend is not None:
        assert routes == {backend}, actual["dispatch"]
    return actual


@pytest.mark.parametrize(
    "schema", [("i8",), ("?", "u8"), ("?", "i1", "u1", "i2", "u2", "i4", "u4", "u8")]
)
@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
def test_original_threshold_native_aliases_keep_both_key_payloads(monkeypatch, schema, mode):
    lk, rk = names(schema)
    result = compare(
        monkeypatch,
        lambda: fixture(schema, size=4096),
        {"keys_left": lk, "keys_right": rk, "join_type": mode},
        lower=False,
    )
    assert result["failure"] is None
    assert all(name in result["output"].colnames for name in lk + rk)
    assert sum(e["event"] == "helper-enter" for e in result["events"]) == 1


@pytest.mark.parametrize("count", range(1, 9))
@pytest.mark.parametrize("container", ["list", "tuple"])
def test_plain_name_sequences_one_to_eight_keys(monkeypatch, count, container):
    schema = ("?", "i1", "u1", "i2", "u2", "i4", "u4", "u8")[: count - 1] + ("u8",)
    lk, rk = names(schema, container)
    compare(monkeypatch, lambda: fixture(schema), {"keys_left": lk, "keys_right": rk})


def test_plain_string_key_names(monkeypatch):
    compare(monkeypatch, lambda: fixture(("i8",)), {"keys_left": "L0", "keys_right": "R0"})


@pytest.mark.parametrize("storage", ["plain", "endian", "strided", "unaligned"])
def test_key_storage_and_suffix_names_preserve_raw_masked_payload(monkeypatch, storage):
    compare(
        monkeypatch,
        lambda: fixture(("?", "u8"), storage=storage),
        {
            "keys_left": ("L0", "L1"),
            "keys_right": ("R0", "R1"),
            "join_type": "outer",
            "uniq_col_name": "{table_name}:{col_name}",
            "table_names": ["blue", "red"],
        },
    )


@pytest.mark.parametrize("mode", ["inner", "left", "right"])
@pytest.mark.parametrize(
    "scope", ["left_key", "right_key", "left_payload", "right_payload", "left_table", "right_table"]
)
def test_keep_order_preparation_output_and_table_merge_callback_state(monkeypatch, mode, scope):
    result = compare(
        monkeypatch,
        lambda: fixture(probe_scope=scope),
        {
            "keys_left": ["L0", "L1"],
            "keys_right": ["R0", "R1"],
            "join_type": mode,
            "keep_order": True,
        },
    )
    assert result["failure"] is None
    helper = next(e for e in result["events"] if e["event"] == "helper-enter")
    assert helper["right_marker"] is (mode == "right")
    assert helper["left_marker"] is (mode != "right")
    assert all(not any(e["markers"]) for e in result["events"] if e["event"] == "table-merge")


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
@pytest.mark.parametrize("keep_order", [False, True])
def test_duplicate_pairs_keep_original_cartesian_order_and_prepare_once(
    monkeypatch, mode, keep_order
):
    # Repeated complete keys are newly admitted when no matching key duplicates
    # on both sides. Check that domain independently before either join runs.
    left, right, _ = fixture(duplicates=True, probe_scope="left_key")
    lc = Counter(zip(np.asarray(left["L0"]).tolist(), np.asarray(left["L1"]).tolist(), strict=True))
    rc = Counter(
        zip(np.asarray(right["R0"]).tolist(), np.asarray(right["R1"]).tolist(), strict=True)
    )
    assert any(count > 1 for count in (*lc.values(), *rc.values()))
    assert all(min(lc.get(key, 0), rc.get(key, 0)) <= 1 for key in lc.keys() | rc.keys())
    result = compare(
        monkeypatch,
        lambda: fixture(duplicates=True, probe_scope="left_key"),
        {
            "keys_left": ["L0", "L1"],
            "keys_right": ["R0", "R1"],
            "join_type": mode,
            "keep_order": keep_order,
        },
        "astropy"
        if (keep_order and mode == "outer") or not fast._ranked_duplicates_supported()
        else "rust",
    )
    assert result["failure"] is None and len(result["output"]) <= 64
    assert sum(e["event"] == "helper-enter" for e in result["events"]) == 1
    assert (
        sum(
            e["event"] == "metadata-copy" and e["label"] == "left_key" and e["phase"] == "prepare"
            for e in result["events"]
        )
        == 1
    )


@pytest.mark.parametrize("fault", ["before", "after"])
@pytest.mark.parametrize("mode", ["inner", "left", "right"])
def test_helper_failure_is_identical_and_always_removes_marker(monkeypatch, fault, mode):
    result = compare(
        monkeypatch,
        lambda: fixture(probe_scope="left_key"),
        {
            "keys_left": ["L0", "L1"],
            "keys_right": ["R0", "R1"],
            "join_type": mode,
            "keep_order": True,
        },
        None,
        helper_fault=fault,
    )
    assert result["failure"] is not None
    assert sum(e["event"] == "helper-enter" for e in result["events"]) == 1
    assert result["after"] == result["before"]


@pytest.mark.parametrize("scope", ["left_key", "right_payload", "left_table"])
def test_metadata_failure_preserves_preparation_and_cleanup_trace(monkeypatch, scope):
    result = compare(
        monkeypatch,
        lambda: fixture(probe_scope=scope, probe_fail=True),
        {"keys_left": ["L0", "L1"], "keys_right": ["R0", "R1"], "keep_order": True},
        None,
    )
    if scope == "left_key":
        assert result["failure"] == (ValueError, "unable to convert data to Column for Table")
        assert result["exception_chain"][-1][:2] == (
            RuntimeError,
            "key-alias metadata failure: left_key",
        )
    else:
        assert result["failure"] == (RuntimeError, "key-alias metadata failure: " + scope)
    assert result["after"] == result["before"]


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
@pytest.mark.parametrize("keep_order", [False, True])
def test_same_input_objects_preserve_explicit_alias_marker_failures(monkeypatch, mode, keep_order):
    result = compare(
        monkeypatch,
        lambda: fixture(shared=True, probe_scope="left_key"),
        {
            "keys_left": ["L0", "L1"],
            "keys_right": ["R0", "R1"],
            "join_type": mode,
            "keep_order": keep_order,
        },
        None if keep_order and mode != "outer" else "astropy" if keep_order else "rust",
    )
    assert result["shared_inputs"]
    assert result["after"] == result["before"]
    if keep_order and mode != "outer":
        assert result["failure"] is not None


@pytest.mark.parametrize(
    "case",
    [
        "none_left",
        "none_right",
        "both_none",
        "keys_both",
        "array_keys",
        "name_subclass",
        "missing_name",
        "repeated_name",
        "empty_names",
        "unequal_lengths",
        "join_funcs",
        "qtable",
        "custom_table",
        "custom_info",
        "masked_key",
        "mismatched_dtype",
        "marker_collision",
        "bad_suffix",
        "unknown_keyword",
    ],
)
def test_ambiguous_and_unsupported_arguments_reach_original_reference(monkeypatch, case):
    variant = (
        case
        if case
        in (
            "qtable",
            "custom_table",
            "custom_info",
            "masked_key",
            "mismatched_dtype",
            "marker_collision",
        )
        else None
    )

    def options(left, right):
        result = {"keys_left": ["L0", "L1"], "keys_right": ["R0", "R1"], "keep_order": True}
        if case == "none_left":
            result["keys_left"] = None
        elif case == "none_right":
            result["keys_right"] = None
        elif case == "both_none":
            result.update(keys_left=None, keys_right=None)
        elif case == "keys_both":
            result["keys"] = ["L0"]
        elif case == "array_keys":
            result.update(keys_left=[np.arange(len(left))], keys_right=[np.arange(len(right))])
        elif case == "name_subclass":
            result["keys_left"] = [NameSubclass("L0"), "L1"]
        elif case == "missing_name":
            result["keys_left"] = ["absent", "L1"]
        elif case == "repeated_name":
            result["keys_left"] = ["L0", "L0"]
        elif case == "empty_names":
            result.update(keys_left=[], keys_right=[])
        elif case == "unequal_lengths":
            result["keys_left"] = ["L0"]
        elif case == "join_funcs":
            result["join_funcs"] = {}
        elif case == "bad_suffix":
            result["uniq_col_name"] = "{missing}"
        elif case == "unknown_keyword":
            result["unknown_keyword"] = True
        return result

    result = compare(
        monkeypatch,
        lambda: fixture(variant=variant),
        options,
        None if case in ("bad_suffix", "unknown_keyword") else "astropy",
    )
    if case == "custom_info":
        assert not any(
            e.get("before_reference") for e in result["events"] if e["event"] == "info-get"
        )
