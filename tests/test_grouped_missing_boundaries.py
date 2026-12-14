"""Finite exhaustive subdomains, atypical layouts and warning-as-error differentials."""

import warnings
from itertools import product

import numpy as np
import pytest
from astropy.table import MaskedColumn, Table
from test_grouped_missing import ADMITTED, MASKED, NAN, fixture, paired
from test_table_scope_group import input_state, table_state

from rastropy import accelerate_tables, capture_dispatch


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("func", MASKED + NAN)
def test_all_nonempty_four_slot_words(dtype, func):
    # Five distinct symbols, exclude only the unique all-missing word. For
    # extrema use finite nonzero inputs to keep the signed-zero guard explicit.
    alphabet = [-3.0, -0.0, 0.0, 5.0, np.nan]
    if func in (np.ma.min, np.ma.max, np.min, np.max):
        alphabet = [-3.0, -2.0, 1.0, 5.0, np.nan]
    seq = np.array(list(product(alphabet, repeat=4))[:-1], dtype=dtype)
    mask = np.isnan(seq)
    assert seq.shape == (624, 4) and (~mask).any(axis=1).all()

    def make():
        values = seq.reshape(-1).copy()
        if func not in NAN:
            values = MaskedColumn(values, mask=mask.reshape(-1).copy())
        return Table({"key": np.repeat(np.arange(len(seq)), 4), "x": values}).group_by("key")

    result = paired(func, make(), make())
    assert result["x"].shape == (624,)


@pytest.mark.parametrize("func", [np.ma.mean, np.ma.median, np.ma.sum, np.nanmedian, np.nanmean])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_packed_read_only_slot_values_and_noncontiguous_mask(func, dtype):
    def make():
        row = np.arange(128 * 7)
        storage = np.zeros(2 * len(row) * np.dtype(dtype).itemsize + 1, dtype="u1")
        view = np.ndarray(len(row) * 2, dtype=dtype, buffer=storage, offset=1)[::2]
        view[:] = np.where(row % 7 == 2, np.nan, 4 + row % 17)
        if func not in NAN:
            mask = np.zeros(len(row) * 2, dtype=bool)[::2]
            mask[:] = np.isnan(view)
            view = MaskedColumn(view, mask=mask, copy=False)
        result = Table({"k": row // 7}).group_by("k")
        result.add_column(view, name="x", copy=False)
        col = result["x"]
        assert not col.flags.aligned and not col.flags.c_contiguous
        col.flags.writeable = False
        if func not in NAN:
            # Astropy copies the mask on table insertion even with copy=False.
            # Install our strided view after insertion on both independent inputs.
            col._mask = mask
            assert not col.mask.flags.c_contiguous
            col._mask.flags.writeable = False
        return result

    paired(func, make(), make())


@pytest.mark.parametrize("func", [np.ma.median, np.ma.mean, np.nanmedian, np.nanmean])
def test_warning_as_error_during_late_group_restores_scope_and_observable_state(func):
    def make():
        g = fixture(missing="nan" if func in NAN else "masked", sizes=(4,))
        if func in NAN:
            g["x"][-4:] = np.nan
        else:
            g["x"].mask[-4:] = True
        return g

    a, b = make(), make()

    def failure(g):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            try:
                g.groups.aggregate(func)
            except Exception as err:
                return type(err), str(err), type(err.__cause__), str(err.__cause__)
            raise AssertionError("warning-as-error produced no failure")

    expected = failure(a)
    with accelerate_tables(aggregate=True) as scope, capture_dispatch() as events:
        actual = failure(b)
    assert scope.restored
    assert actual == expected
    assert input_state(a) == input_state(b)
    assert not any(kind == "rust" for _, kind, _ in events)


@pytest.mark.parametrize("func", [np.ma.median, np.ma.mean, np.nanmedian, np.nanmean])
def test_string_omission_order_after_native_column(func):
    from test_table_scope_group import evaluate

    kind = "nan" if func in NAN else "masked"
    a, b = (fixture(missing=kind, sizes=(3,)) for _ in range(2))
    for table in (a, b):
        table["text"] = ["missing"] * len(table)
        table["later"] = table["x"].copy()
    ordinary, ee, ew = evaluate(lambda: a.groups.aggregate(func))
    with accelerate_tables(aggregate=True), capture_dispatch() as events:
        actual, ae, aw = evaluate(lambda: b.groups.aggregate(func))
    assert (ee, ew) == (ae, aw) and ew and ee is None
    assert "text" not in actual.colnames and actual.colnames[-1] == "later"
    assert table_state(actual) == table_state(ordinary)
    assert input_state(a) == input_state(b)
    assert sum(n for (_, kind, _), n in events.items() if kind == "rust") == 2 * ADMITTED
