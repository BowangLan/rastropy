"""Masked visit statistics on the original Astropy classes and the local facade."""

import functools
import io
import pickle
import warnings
from itertools import product

import numpy as np
import pytest
from astropy.stats import mad_std, median_absolute_deviation, sigma_clipped_stats
from astropy.table import MaskedColumn, QTable, Table
from astropy.table.groups import ColumnGroups, TableGroups
from test_grouped_sigma import ADMITTED, Trace
from test_table_scope_group import array_state, input_state, table_state

import rastropy as rt
from rastropy import _native
from rastropy.table import Table as Local

CALLS = (
    (np.std, "std"),
    (np.var, "var"),
    (np.ma.std, "ma.std"),
    (np.ma.var, "ma.var"),
    (mad_std, "mad_std"),
    (median_absolute_deviation, "median_absolute_deviation"),
    (sigma_clipped_stats, "sigma_clipped_stats"),
)


def make(cls=Table, dtype="f4", kind="ordinary"):
    rng = np.random.default_rng(273)
    lengths = np.resize([2, 3, 4, 7, 8, 9, 17, 31, 64, 127, 128, 129], 128)
    lengths[-7:] = [255, 256, 257, 511, 1024, 2049, 4096]
    if kind == "oversize":
        lengths[-1] += 1
    ids = np.repeat(np.arange(len(lengths)), lengths)
    n = len(ids)
    values = rng.normal(17, 0.2, n).astype(dtype)
    values[::12] += 2
    mask = rng.random(n) < 0.37
    mask[np.cumsum(lengths) - 1] = False
    values[:2] = [-0.0, 0.0]
    mask[:2] = [True, False]
    order = rng.permutation(n)
    col = MaskedColumn(values[order], mask=mask[order], fill_value=-99, name="mag")
    col.description = "observed magnitude"
    col.meta = {"bands": ["r"]}
    col.format = ".6f"
    if cls is not QTable:
        col.unit = "mag"
    t = cls(dict(source=ids[order], mag=col), meta={"release": [24]}).group_by("source")
    x = t["mag"]
    if kind == "readonly":
        x.flags.writeable = x._mask.flags.writeable = False
        t.groups.indices.flags.writeable = False
    if kind == "hard":
        x.harden_mask()
    if kind == "all":
        x.mask[-lengths[-1] :] = True
    if kind == "nan":
        x[-1] = np.nan
    if kind == "hidden":
        np.asarray(x)[x.mask] = np.resize([np.nan, np.inf, -np.inf], x.mask.sum())
    return t


def observe(t, fn, direct=False):
    col = t["mag"]
    before = input_state(t)
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        out = (col if direct else t).groups.aggregate(fn)
    notices = [(w.category, str(w.message)) for w in log]
    if not direct and "mag" not in out.colnames:
        # Some Astropy versions cannot assemble a list containing the
        # masked MAD result of a NaN group. TableGroups drops that column.
        assert out.colnames == ["source"] and notices
        return ((before, input_state(t), table_state(out), notices),)
    result = out if direct else out["mag"]
    assert type(result) is MaskedColumn
    assert not np.shares_memory(result, col)
    assert not np.shares_memory(result.mask, col.mask)
    state = (
        before,
        input_state(t),
        table_state(t, grouped=True),
        pickle.dumps(out, protocol=5),
        array_state(result),
        array_state(result.mask),
        result.fill_value,
        notices,
    )
    result[0] = 0
    result.mask[0] = True
    result.info.meta["bands"].append("g")
    return state, input_state(t), table_state(t, grouped=True), pickle.dumps(out, protocol=5)


def paired(factory, fn, label, direct=False, native=True):
    original = ColumnGroups.aggregate, TableGroups.aggregate
    with rt.use_backend("astropy"):
        expected = observe(factory(), fn, direct)
    t = factory()
    with (
        rt.capture_dispatch() as log,
        rt.accelerate_tables(
            aggregate=not direct and type(t) is not Local, columns=direct
        ) as scope,
    ):
        got = observe(t, fn, direct)
    assert scope.restored and original == (ColumnGroups.aggregate, TableGroups.aggregate)
    assert got == expected
    backend = "column" if direct else "table"
    assert log[f"{backend}.groups.aggregate", "rust", label] == int(native and ADMITTED)
    return got[0][-1]


@pytest.mark.parametrize("fn,label", CALLS)
@pytest.mark.parametrize(
    "cls,dtype,direct",
    [
        (Table, "f4", False),
        (Local, ">f8", False),
        (QTable, ">f4", False),
        (Table, "f8", True),
        (Table, "f4", True),
    ],
)
def test_columns_and_table_state(fn, label, cls, dtype, direct):
    assert not paired(lambda: make(cls, dtype, "readonly"), fn, label, direct)


@pytest.mark.parametrize("fn,label", CALLS)
@pytest.mark.parametrize("kind", ["hard", "all", "nan", "oversize", "hidden"])
def test_rejected_column_preserves_warnings(fn, label, kind):
    # Only SigmaClip removes masked slots before any arithmetic.
    native = kind == "hidden" and fn is sigma_clipped_stats
    warnings_ = paired(lambda: make(kind=kind), fn, label, native=native)
    if kind == "all" and fn is sigma_clipped_stats:
        assert warnings_ and set(warnings_) == {
            (UserWarning, "Warning: converting a masked element to nan.")
        }


@pytest.mark.parametrize("fn,label", CALLS)
def test_every_small_mask_and_tie(fn, label):
    def catalog():
        # 5**4 words, excluding the single all-hidden case.
        data = np.array(list(product([-0.0, 0.0, -3.0, 5.0, 99.0], repeat=4))[:-1]).ravel()
        col = MaskedColumn(data, mask=data == 99, meta={"bands": ["r"]})
        return Table(dict(k=np.arange(len(data)) // 4, mag=col)).group_by("k")

    paired(catalog, fn, label)


@pytest.mark.parametrize("kind", ["f4", "f8"])
def test_all_eight_lane_masks_and_variance_tree(kind):
    flags = ((np.arange(255)[:, None] >> np.arange(8)) & 1).astype("u1")
    values = np.tile([3, -6, 1, 4, 8, 3, -2, 0], (255, 1)).astype(kind)
    starts = np.arange(255, dtype=np.intp) * 8
    expected = np.array(
        [np.var(MaskedColumn(v, mask=f)) for f, v in zip(flags, values, strict=True)]
    )
    actual = _native.segmented_masked_reduce(values.ravel(), starts, flags.ravel(), "var")
    assert actual.tobytes() == expected.tobytes()
    assert actual[3] == 10.222222222222223


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_trace_after_removing_masked_visits(dtype):
    f = _native.segmented_sigma_f32 if dtype is np.float32 else _native.segmented_sigma_f64
    x = np.array([0] * 64 + [1, 10, 100, 1000, 10000, 100000], dtype)
    z = np.empty(2 * x.size, dtype)
    z[::2], z[1::2] = x, np.nan
    flags = (np.arange(z.size) % 2).astype("u1")
    bounds = np.array([0, len(z)], dtype=np.intp)
    flags.flags.writeable = z.flags.writeable = False
    before = z.tobytes(), flags.tobytes()
    values, steps = f(z, bounds, audit=True, mask=flags)
    assert before == (z.tobytes(), flags.tobytes())
    trace = Trace()
    trace.bounds = []
    data = MaskedColumn(z, mask=flags)
    trace(data, masked=False)
    assert steps[0].tobytes() == np.array(trace.bounds, dtype=dtype).tobytes()
    assert steps[0, :, 2].tolist() == [69, 68, 67, 66, 65]
    assert values.tobytes() == np.array(sigma_clipped_stats(data), dtype=dtype).tobytes()
    for v in (1, 2, 255):
        assert f(z, bounds, mask=np.full(z.size, v, "u1")) is None
    with pytest.raises(ValueError, match="mask"):
        f(z, bounds, mask=flags[:-1])
    with pytest.raises(ValueError, match="contiguous"):
        f(z, bounds, mask=np.zeros(z.size * 2, "u1")[::2])


@pytest.mark.parametrize("fn", [np.std, np.ma.var, sigma_clipped_stats])
def test_late_all_masked_warning_as_error_and_scope_exit(fn):
    def run():
        g = make(kind="all")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(TypeError) as error:
                g["mag"].groups.aggregate(fn)
        return str(error.value), type(error.value.__cause__), input_state(g)

    expected = run()
    with rt.accelerate_tables(columns=True) as scope:
        assert run() == expected
    assert scope.restored and expected[1] is UserWarning


def test_mutation_and_independent_fallback():
    t = make()
    original = t["mag"]
    shifted = functools.partial(np.std, ddof=1)
    with rt.accelerate_tables(aggregate=True) as scope, rt.capture_dispatch() as calls:
        for change in (False, True):
            if change:
                original.mask[0] = False
                original[0] = 3.125
            for fn in (np.std, shifted, sigma_clipped_stats):
                with rt.use_backend("astropy"), warnings.catch_warnings(record=True) as old:
                    warnings.simplefilter("always")
                    expected = t.groups.aggregate(fn)
                with warnings.catch_warnings(record=True) as actual:
                    warnings.simplefilter("always")
                    assert table_state(t.groups.aggregate(fn)) == table_state(expected)
                assert [(w.category, str(w.message)) for w in actual] == [
                    (w.category, str(w.message)) for w in old
                ]
    assert scope.restored
    for name in ("std", "sigma_clipped_stats"):
        assert calls["table.groups.aggregate", "rust", name] == 2 * int(ADMITTED)


@pytest.mark.parametrize("fn,label", CALLS)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_fits_round_trip_preserves_hidden_nan_state(fn, label, dtype):
    n = 128 * 17
    rng = np.random.default_rng(274)
    mag = MaskedColumn(rng.normal(17, 0.2, n).astype(dtype), mask=np.arange(n) % 3 == 0, unit="mag")
    f = io.BytesIO()
    Table(dict(source=np.arange(n) % 128, mag=mag)).write(f, format="fits")
    data = f.getvalue()

    def read():
        t = Table.read(io.BytesIO(data), format="fits", memmap=False)
        x = t["mag"]
        x.meta["bands"] = ["r"]
        assert x.dtype.str == ">" + dtype
        assert x.mask.any() and np.isnan(np.asarray(x)[x.mask]).all()
        return t.group_by("source")

    assert not paired(read, fn, label)


@pytest.mark.parametrize("kind,word", [("f4", 0x7FC00001), ("f8", 0x7FF8000000000001)])
@pytest.mark.parametrize("name", ["std", "var", "mad"])
def test_quiet_nan_sign_and_payload_and_signaling_rejection(kind, word, name):
    starts = np.arange(128, dtype=np.intp) * 3
    v = np.tile(np.array([1, 0, 3], dtype=kind), len(starts))
    bits = v.view("u" + kind[1])
    flags = np.tile(np.array([0, 1, 0], dtype="u1"), len(starts))
    sign = 1 << (8 * v.itemsize - 1)
    for signed in (word, word | sign):
        bits[1::3] = signed
        before = v.tobytes()
        got = _native.segmented_masked_reduce(v, starts, flags, name)
        assert got.tobytes() == np.ones(len(starts), dtype="f8").tobytes()
        assert before == v.tobytes()
        assert _native.segmented_masked_reduce(v, starts, flags * 0, name) is None
        bits[-2] = signed & ~(1 << (22 if v.itemsize == 4 else 51))
        assert _native.segmented_masked_reduce(v, starts, flags, name) is None


@pytest.mark.parametrize("dtype", ["i1", "u1", ">i2", ">u2", ">i4", ">u4"])
def test_masked_integer_clip_exact_widening(dtype):
    def counts():
        info = np.iinfo(dtype)
        data = np.tile(np.array([info.min, 1, 2, 3, info.max], dtype=dtype), 128)
        x = MaskedColumn(data, mask=np.arange(len(data)) % 7 == 1, meta={"bands": ["r"]})
        return Table(dict(source=np.arange(len(x)) // 5, mag=x)).group_by("source")

    assert not paired(counts, sigma_clipped_stats, "sigma_clipped_stats")
