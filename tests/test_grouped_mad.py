"""Grouped variability measurements against the original Astropy callback loop."""

import functools
import importlib
import warnings
from contextlib import nullcontext

import astropy
import numpy as np
import pytest
from astropy import stats as reference
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table.groups import TableGroups
from astropy.utils.exceptions import AstropyUserWarning
from test_table_scope_group import evaluate, input_state, table_state

import rastropy as r
from rastropy import _native, stats
from rastropy.table import QTable as LocalQ
from rastropy.table import Table as Local

NATIVE = (
    np.__version__ == "2.5.5"
    and astropy.__version__ == "7.2.4"
    and np.getbufsize() == 8192
    and _native.short_stack_fp_supported()
)
REFERENCE = TableGroups.aggregate


def catalog(cls, dtype, count=128, variant="ordinary"):
    rng = np.random.default_rng(241)
    lengths = np.resize([1, 2, 3, 4, 7, 8, 15, 16, 31, 64, 129, 255], count)
    if variant == "max":
        lengths[-1] = 4096
    elif variant == "oversized":
        lengths[-1] = 4097
    key = np.repeat(np.arange(count), lengths)
    y = rng.standard_normal(key.size).astype(dtype)
    y[:10] = [
        -0.0,
        -0.0,
        0.0,
        -1.0,
        0.0,
        1.0,
        1.0,
        np.nextafter(np.float32(1), np.float32(2)),
        1.0,
        1.0,
    ]
    if variant == "ties":
        y[:] = np.resize([-0.0, 0.0, 0.05, -1.0, 1.0, 1.5, -2.0], key.size)
    if variant == "adjacent":
        y[::2] = 1.0
        y[1::2] = np.nextafter(np.dtype(dtype).type(1), np.dtype(dtype).type(2))
    if variant == "limit":
        y[:] = np.resize([2.0**-63, 2.0**50, -(2.0**50), -(2.0**-63)], key.size)
    if variant in ("nan", "inf", "large", "tiny"):
        y[-1] = {
            "nan": np.nan,
            "inf": np.inf,
            "large": 2.0**51 if y.itemsize == 4 else 1.0e101,
            "tiny": 2.0**-64 if y.itemsize == 4 else 1.0e-101,
        }[variant]
    order = rng.permutation(key.size)
    x = Column(y[order])
    if variant == "mask":
        x = MaskedColumn(x, mask=(np.arange(len(x)) % 9) == 2)
    data = cls({"id": key[order], "mag": x}, meta={"survey": ["ZTF"]})
    if cls not in (LocalQ, QTable):
        data["mag"].unit = "mag"
    data["mag"].description = "visit magnitude"
    data["mag"].format = ".6f"
    data["mag"].meta = {"bands": [1, 2]}
    if variant == "extra":
        data["label"] = np.full(len(x), "Z")
    if variant == "integer":
        data["mag"] = np.arange(len(x))
    if variant == "quantity":
        data["mag"].unit = "mag"
    grouped = data.group_by("id")
    if variant == "readonly":
        grouped["mag"].flags.writeable = False
    return grouped


def observe(t, fn):
    before = input_state(t)
    result, err, notices = evaluate(lambda: t.groups.aggregate(func=fn))
    after = input_state(t)
    history = [before, after, table_state(t, grouped=True)]
    if result is not None:
        history.append(table_state(result))
        if "mag" in result.colnames:
            assert not np.shares_memory(result["mag"], t["mag"])
            result["mag"][0] = result["mag"][-1]
            if "bands" in (result["mag"].info.meta or {}):
                result["mag"].info.meta["bands"].append(3)
            history.append(table_state(result))
            history.append(table_state(t, grouped=True))
    return history, err, notices


def pair(factory, fn, expect=True):
    with r.use_backend("astropy"):
        a = factory()
        old = observe(a, fn)
    b = factory()
    scope = r.accelerate_tables(aggregate=True) if type(b) in (Table, QTable) else nullcontext()
    with r.capture_dispatch() as routes, scope:
        new = observe(b, fn)
    assert REFERENCE is TableGroups.aggregate
    assert old == new
    assert old[1] is None
    calls = sum(
        n
        for (key, backend, _), n in routes.items()
        if key == "table.groups.aggregate" and backend == "rust"
    )
    assert calls == int(expect and NATIVE)
    return old


@pytest.mark.parametrize(
    "cls", [Table, QTable, Local, LocalQ], ids=["astropy", "astropy-q", "local", "local-q"]
)
@pytest.mark.parametrize(
    "fn",
    [
        reference.mad_std,
        reference.median_absolute_deviation,
        stats.mad_std,
        stats.median_absolute_deviation,
    ],
    ids=["std", "mad", "local-std", "local-mad"],
)
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
def test_callbacks_and_state(cls, fn, dtype):
    _, _, seen = pair(lambda: catalog(cls, dtype), fn)
    assert not seen


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("fn", [reference.mad_std, reference.median_absolute_deviation])
@pytest.mark.parametrize(
    "variant",
    [
        "max",
        "oversized",
        "limit",
        "adjacent",
        "ties",
        "readonly",
        "nan",
        "inf",
        "tiny",
        "large",
        "integer",
        "mask",
        "extra",
        "quantity",
    ],
)
def test_edges(dtype, fn, variant):
    cls = QTable if variant == "quantity" else Table
    ok = variant in ("max", "limit", "adjacent", "ties", "readonly", "extra", "mask")
    _, _, seen = pair(lambda: catalog(cls, dtype, variant=variant), fn, ok)
    if variant == "extra":
        assert len(seen) == 1 and seen[0][0] is AstropyUserWarning


@pytest.mark.parametrize("count", [127, 128, 129])
def test_group_counts(count):
    pair(lambda: catalog(Table, "f4", count=count), reference.mad_std, count >= 128)


def test_warning_exception_in_mixed_table():
    def run():
        with warnings.catch_warnings():
            warnings.simplefilter("error", AstropyUserWarning)
            catalog(Table, "f4", variant="extra").groups.aggregate(reference.mad_std)

    with pytest.raises(AstropyUserWarning) as old:
        run()
    with r.accelerate_tables(aggregate=True), pytest.raises(AstropyUserWarning) as new:
        run()
    assert str(new.value) == str(old.value) and TableGroups.aggregate is REFERENCE


def test_changed_dependency_and_replacements(monkeypatch):
    def proxy(*args, **kwargs):
        return reference.mad_std(*args, **kwargs)

    def make():
        return catalog(Table, "f4")

    for fn in (proxy, functools.partial(reference.mad_std, ignore_nan=True)):
        pair(make, fn, False)
    with np.errstate(over="raise"):
        pair(make, reference.mad_std, False)
    original = reference.median_absolute_deviation
    calls = []

    def shifted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs) + 1

    monkeypatch.setattr(reference.funcs, "median_absolute_deviation", shifted)
    pair(make, reference.mad_std, False)
    assert len(calls) == 256


def test_reload_preserves_current_callbacks_and_delegates_stale_aliases():
    def make():
        return catalog(Table, "f4")

    old = stats.mad_std
    importlib.reload(stats)
    assert old is not stats.mad_std
    pair(make, old, False)
    for module in (reference, stats):
        pair(make, module.mad_std)
        pair(make, module.median_absolute_deviation)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_direct_buffers(dtype):
    kernel = _native.segmented_reduce_f32 if dtype == "f4" else _native.segmented_reduce
    values = np.array([-0.0, 1.0, 1.0, 1.0, 5.0], dtype=dtype)
    cut = np.array([0, 1, 3, 5], dtype=np.intp)
    for item in (values, cut):
        item.flags.writeable = False
    before = values.tobytes(), cut.tobytes()
    out = kernel(values, cut, "mad")
    if NATIVE:
        assert out.tobytes() == np.array([0.0, 0.0, 2.0], dtype=dtype).tobytes()
    assert before == (values.tobytes(), cut.tobytes())
    for breaks in ([], [0, 0, 5], [0, -1, 5], [1, 5], [0, 4], [0, 6]):
        with pytest.raises(ValueError, match="partition"):
            kernel(values, np.array(breaks, dtype=np.intp), "mad")
    # The f64 helper delegates the contiguity check to PyO3. The f32
    # helper rejects a non-contiguous buffer before forming the slice.
    with pytest.raises(TypeError if dtype == "f8" else ValueError, match="contiguous"):
        kernel(values[::2], np.array([0, 3], dtype=np.intp), "mad")
    raw = np.frombuffer(b"X" + values.tobytes(), dtype=dtype, offset=1)
    with pytest.raises(ValueError):
        kernel(raw, cut, "mad")
    assert (
        kernel(
            np.append(values, np.array([np.nan], dtype=dtype)),
            np.array([0, 2, 6], dtype=np.intp),
            "mad",
        )
        is None
    )
