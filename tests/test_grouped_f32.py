"""Binary32 grouped reductions against independent Astropy scalar callbacks."""

import copy
import functools
import warnings

import astropy.table as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.table.groups import ColumnGroups
from astropy.table.groups import TableGroups as ReferenceGroups
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose, assert_array_equal

from rastropy import capture_dispatch, use_backend
from rastropy.table import QTable, Table

FUNCTIONS = (np.median, np.std, np.var, np.min, np.max)
NATIVE_VERSION = np.__version__ == "2.5.5"
DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}


@pytest.fixture(autouse=True)
def restore_numpy_context():
    errors = np.seterr(**DEFAULT_ERRORS)
    buffer_size = np.setbufsize(8192)
    callback = np.geterrcall()
    try:
        yield
    finally:
        np.seterr(**errors)
        np.setbufsize(buffer_size)
        np.seterrcall(callback)


def capture(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result, error = call(), None
        except Exception as exc:
            result, error = None, (type(exc), str(exc))
    return result, error, [(warning.category, str(warning.message)) for warning in caught]


def oracle(grouped, func):
    # The reference method calls ColumnGroups.aggregate, never the local native
    # aggregate override; retaining the local table class also checks assembly.
    return ReferenceGroups.aggregate(grouped.groups, func)


def f32_bits(values):
    return np.asarray(values, dtype=np.float32).view(np.uint32)


def assert_column(actual, expected, func):
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype
    assert actual.shape == expected.shape
    for attr in ("name", "unit", "format", "description", "meta"):
        assert getattr(actual.info, attr) == getattr(expected.info, attr)
    if hasattr(expected, "mask"):
        assert_array_equal(actual.mask, expected.mask)
        a, e = actual.data.data, expected.data.data
    else:
        a, e = np.asarray(actual), np.asarray(expected)
    if e.dtype.kind == "f" and e.dtype.itemsize == 4:
        # allclose can hide both an ULP difference and the sign of zero.
        assert_array_equal(f32_bits(a), f32_bits(e))
    elif e.dtype.kind == "f" and func in (np.std, np.var):
        # Mixed f64 payloads keep their existing, separately specified budget.
        assert_allclose(a, e, rtol=2e-12, atol=2e-12, equal_nan=True)
    else:
        assert_array_equal(a, e)
        if e.dtype.kind == "f":
            assert_array_equal(np.signbit(a), np.signbit(e))


def assert_result(actual, expected, func):
    assert type(actual) is type(expected)
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta
    assert actual.masked == expected.masked
    for name in expected.colnames:
        assert_column(actual[name], expected[name], func)
    assert_array_equal(actual.groups.indices, expected.groups.indices)
    assert actual.groups.keys is expected.groups.keys is None


def routes_for_aggregate(routes):
    return {backend for (op, backend, reason) in routes if op == "table.groups.aggregate"}


def assert_native(routes):
    assert routes_for_aggregate(routes) == ({"rust"} if NATIVE_VERSION else {"astropy"})


def fixture(per_group=8, groups=128, seed=902, exponent=0, offset=0, cls=Table):
    rng = np.random.default_rng(seed)
    values = rng.uniform(1.25, 2.75, size=(groups, per_group))
    # Force a nondegenerate spread without relying on probabilistic eligibility.
    values[:, 0] = 1.0
    if per_group > 1:
        values[:, 1] = 3.0
    values = ((values + offset) * 2.0**exponent).astype(np.float32)
    grouped = cls(
        {"id": np.repeat(np.arange(groups, dtype=np.int64), per_group), "flux": values.ravel()},
        meta={"survey": {"name": "synthetic", "releases": [1]}},
    ).group_by("id")
    decorate(grouped["flux"])
    return grouped


def decorate(column):
    column.unit = u.Jy
    column.info.description = "Float32 photometry"
    column.info.format = ".6g"
    column.info.meta = {"calibration": [{"release": 1}]}


def install_layout(grouped, layout):
    original = np.asarray(grouped["flux"]).copy()
    if layout == "big_endian":
        values = original.astype(">f4")
    elif layout == "strided":
        values = np.repeat(original, 2)[::2]
    elif layout == "reversed":
        values = original[::-1]
    elif layout == "unaligned":
        raw = np.zeros(original.nbytes + 1, dtype=np.uint8)
        values = np.ndarray(original.shape, dtype=np.float32, buffer=raw, offset=1)
        values[:] = original
    else:
        values = original.copy()
        values.flags.writeable = False
    grouped.replace_column("flux", reference.Column(values, name="flux", copy=False), copy=False)
    decorate(grouped["flux"])
    assert np.shares_memory(np.asarray(grouped["flux"]), values)
    if layout in ("strided", "reversed"):
        assert not np.asarray(grouped["flux"]).flags.c_contiguous
    elif layout == "unaligned":
        assert not np.asarray(grouped["flux"]).flags.aligned
    elif layout == "readonly":
        assert not np.asarray(grouped["flux"]).flags.writeable
    return values


def quiet_fixture(per_group, ulps=1, constant=None):
    grouped = fixture(per_group=per_group)
    values = np.empty((128, per_group), dtype=np.float32)
    for group in range(128):
        center = np.float32(constant if constant is not None else [0.1, 17.3, 0.023][group % 3])
        if constant is not None:
            sample = np.full(per_group, center, dtype=np.float32)
        else:
            center_bits = int(center.view(np.uint32))
            lower, upper = np.asarray(
                [center_bits - ulps, center_bits + ulps], dtype=np.uint32
            ).view(np.float32)
            pattern = group % 4
            if pattern == 0:
                sample = np.resize(np.asarray([lower, center, upper], dtype=np.float32), per_group)
            elif pattern in (1, 2):
                sample = np.full(per_group, center, dtype=np.float32)
                sample[group % per_group] = upper if pattern == 1 else lower
            else:
                sample = np.full(per_group, lower, dtype=np.float32)
                sample[-max(1, per_group // 16) :] = upper
            sample = np.roll(sample, group % per_group)
        # Each column mixes powers of two, signs, rounded means and group shapes.
        values[group] = np.ldexp(sample, [-12, 0, 12][(group // 3) % 3])
        if group % 2:
            values[group] *= np.float32(-1)
    grouped["flux"][:] = values.ravel()
    return grouped


def compare(grouped, func):
    expected, error, expected_warnings = capture(lambda: oracle(grouped, func))
    with capture_dispatch() as routes:
        actual, actual_error, actual_warnings = capture(lambda: grouped.groups.aggregate(func))
    assert actual_error == error
    assert actual_warnings == expected_warnings
    if error is None:
        assert_result(actual, expected, func)
    return actual, routes, actual_warnings


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
@pytest.mark.parametrize("per_group", [1, 2, 3, 7, 8, 9, 31, 127, 128, 129, 257, 4096])
def test_public_reductions_match_float32_bits_at_reduction_boundaries(func, per_group):
    grouped = fixture(per_group)
    groups_object = grouped.groups
    indices_object = groups_object.indices
    keys_object = groups_object.keys
    values_before = {name: grouped[name].copy() for name in grouped.colnames}
    metadata_before = copy.deepcopy(grouped.meta)
    indices_before = indices_object.copy()
    keys_before = keys_object.copy()
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert actual["flux"].dtype == np.dtype(np.float32)
    assert grouped.groups is groups_object
    assert grouped.groups.indices is indices_object
    assert grouped.groups.keys is keys_object
    assert_array_equal(indices_object, indices_before)
    assert_array_equal(keys_object, keys_before)
    assert grouped.meta == metadata_before
    for name in grouped.colnames:
        assert_column(grouped[name], values_before[name], func)
        assert not np.shares_memory(np.asarray(actual[name]), np.asarray(grouped[name]))
    actual["flux"].info.meta["calibration"][0]["release"] = 99
    assert grouped["flux"].info.meta == {"calibration": [{"release": 1}]}


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize("exponent", [-50, -20, 0, 20, 40])
@pytest.mark.parametrize("offset", [0, 32, 512])
def test_float32_scatter_bits_across_scale_and_offset(func, exponent, offset):
    grouped = fixture(per_group=129, exponent=exponent, offset=offset)
    actual, routes, warns = compare(grouped, func)
    if exponent == -50:
        # This fixed random sample includes an individual residual below the
        # conservative centered-value guard, despite an ordinary total spread.
        assert routes_for_aggregate(routes) == {"astropy"}
    else:
        assert_native(routes)
    assert not warns and np.all(np.isfinite(actual["flux"]))


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize("exponent", [-50, -60, -63])
def test_well_conditioned_float32_scatter_remains_native_at_small_normal_scales(func, exponent):
    grouped = fixture(per_group=128)
    # An even two-level sample has no arbitrarily tiny individual residual.
    # At exponent -63 its variance is exactly the smallest normal float32.
    grouped["flux"][:] = np.tile(np.asarray([1.0, 3.0], dtype=np.float32), len(grouped) // 2)
    grouped["flux"] *= np.float32(2.0**exponent)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert np.all(np.asarray(actual["flux"]) > 0)


@given(
    seed=st.integers(0, 2**32 - 1),
    exponent=st.integers(-40, 35),
    offset=st.sampled_from([0, 8, 64, 256]),
    func=st.sampled_from(FUNCTIONS),
)
@settings(max_examples=25, deadline=None)
def test_random_variable_partitions_use_exact_astropy_oracle(seed, exponent, offset, func):
    rng = np.random.default_rng(seed)
    lengths = rng.integers(2, 130, size=128)
    arrays = []
    for length in lengths:
        values = rng.uniform(1.25, 2.75, size=length)
        values[:2] = [1.0, 3.0]
        arrays.append(((values + offset) * 2.0**exponent).astype(np.float32))
    grouped = Table(
        {
            "id": np.repeat(np.arange(lengths.size, dtype=np.int64), lengths),
            "flux": np.concatenate(arrays),
        }
    ).group_by("id")
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert actual["flux"].dtype == np.dtype(np.float32)


@pytest.mark.parametrize("layout", ["big_endian", "strided", "reversed", "unaligned", "readonly"])
@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
def test_float32_layout_normalization_preserves_caller_buffers(layout, func):
    grouped = fixture(per_group=9)
    values = install_layout(grouped, layout)
    before = f32_bits(values).copy()
    dtype_before = values.dtype
    writeable_before = values.flags.writeable
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert_array_equal(f32_bits(values), before)
    assert values.dtype == dtype_before and values.flags.writeable == writeable_before
    assert not np.shares_memory(np.asarray(actual["flux"]), values)


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
@pytest.mark.parametrize("bad", ["nan", "positive_inf", "negative_inf", "subnormal", "huge"])
def test_late_out_of_domain_group_uses_reference_values_and_warnings(func, bad):
    grouped = fixture(per_group=3)
    if bad == "nan":
        replacement = [np.nan] * 3
    elif bad == "positive_inf":
        replacement = [np.inf] * 3
    elif bad == "negative_inf":
        replacement = [-np.inf] * 3
    elif bad == "subnormal":
        replacement = [np.nextafter(np.float32(0), np.float32(1))] * 3
    else:
        replacement = [np.finfo(np.float32).max] * 3
    grouped["flux"][-3:] = np.asarray(replacement, dtype=np.float32)
    before = f32_bits(grouped["flux"]).copy()
    actual, routes, warns = compare(grouped, func)
    assert routes_for_aggregate(routes) == {"astropy"}
    assert_array_equal(f32_bits(grouped["flux"]), before)
    assert actual["flux"].dtype == np.dtype(np.float32)


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize(
    "case",
    [
        "constant",
        "near_constant",
        "mean_rounding",
        "mean_underflow",
        "square_underflow",
        "variance_underflow",
    ],
)
def test_quiet_samples_and_intermediate_underflow_guards_preserve_reference(func, case):
    grouped = fixture(per_group=3)
    if case == "constant":
        values = [0.1] * 3
    elif case == "near_constant":
        values = [1.0, 1.0 + 2.0**-12, 1.0]
    elif case == "mean_rounding":
        values = [1.0, 1.0, 1.0 + 2.0**-23]
    elif case == "mean_underflow":
        values = [0.0, np.finfo(np.float32).tiny, 0.0]
    elif case == "square_underflow":
        values = [0.0, 2.0**-64, 0.0]
    else:
        values = [-(2.0**-63), 2.0**-63, 0.0]
    grouped["flux"][-3:] = np.asarray(values, dtype=np.float32)
    actual, routes, warns = compare(grouped, func)
    if case in {"constant", "near_constant", "mean_rounding"}:
        assert_native(routes)
    else:
        assert routes_for_aggregate(routes) == {"astropy"}
    if case == "mean_rounding":
        # This empirical oracle must retain f32 centering. Casting a centered
        # f64 result back gives a different variance for these ordinary numbers.
        sample = np.asarray(values, dtype=np.float32)
        reference_variance = np.var(sample)
        widened_variance = np.float32(np.var(sample.astype(np.float64)))
        assert reference_variance.view(np.uint32) != widened_variance.view(np.uint32)


def test_median_selected_pair_underflow_delegates():
    grouped = fixture(per_group=2)
    minimum = np.float32(np.finfo(np.float32).tiny)
    grouped["flux"][-2:] = [minimum, -np.nextafter(minimum, np.float32(np.inf))]
    actual, routes, warns = compare(grouped, np.median)
    assert routes_for_aggregate(routes) == {"astropy"}


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
@pytest.mark.parametrize(
    "zeros", [[-0.0], [-0.0, -0.0], [-0.0, 0.0], [0.0, -0.0], [0.0, -0.0, 0.0]]
)
def test_signed_zero_scalar_bits_and_reference_extrema_ties(func, zeros):
    grouped = fixture(per_group=len(zeros))
    grouped["flux"][-len(zeros) :] = np.asarray(zeros, dtype=np.float32)
    actual, routes, warns = compare(grouped, func)
    if func in (np.min, np.max):
        assert routes_for_aggregate(routes) == {"astropy"}
    else:
        assert_native(routes)
    assert actual["flux"].dtype == np.dtype(np.float32)


@pytest.mark.parametrize(
    "func", [np.median, np.min, np.max], ids=lambda function: function.__name__
)
def test_nonzero_constant_values_are_native_for_selection_reducers(func):
    grouped = fixture(per_group=7)
    grouped["flux"][:] = np.float32(0.1)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize("constant", [0.1, 17.3, 0.023])
@pytest.mark.parametrize(
    "per_group", [1, 2, 3, 7, 8, 9, 15, 16, 17, 31, 127, 128, 129, 255, 256, 257, 4095, 4096]
)
def test_constant_float32_scatter_preserves_each_reference_rounding_stage(
    func, constant, per_group
):
    grouped = quiet_fixture(per_group, constant=constant)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert actual["flux"].dtype == np.dtype(np.float32)


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
def test_reference_nonzero_constant_scatter_is_not_replaced_by_mathematical_zero(func):
    scalar_sample = np.full(7, np.float32(0.1), dtype=np.float32)
    assert func(scalar_sample) > 0  # The rounded f32 mean differs from its inputs.
    grouped = quiet_fixture(7, constant=0.1)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert np.all(np.asarray(actual["flux"]) > 0)


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize("ulps", [1, 2, 4, 16, 256])
@pytest.mark.parametrize("per_group", [2, 3, 7, 8, 127, 128, 129, 4096])
def test_quiet_ulp_neighbors_outliers_and_unbalanced_samples_match_exact_bits(
    func, ulps, per_group
):
    # One column includes balanced +/-ULP values, one high/low outlier, and
    # heavily unbalanced counts, with different original order per group.
    grouped = quiet_fixture(per_group, ulps=ulps)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns


@given(
    ulps=st.integers(1, 256),
    per_group=st.one_of(st.sampled_from([7, 8, 9, 127, 128, 129, 4096]), st.integers(2, 4096)),
    func=st.sampled_from([np.std, np.var]),
)
@settings(max_examples=20, deadline=None)
def test_random_quiet_float32_distributions_against_astropy(ulps, per_group, func):
    grouped = quiet_fixture(per_group, ulps=ulps)
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns


@pytest.mark.parametrize("func", [np.std, np.var], ids=lambda function: function.__name__)
@pytest.mark.parametrize("per_group", [8, 129])
@pytest.mark.parametrize("layout", ["big_endian", "strided", "reversed", "unaligned", "readonly"])
def test_quiet_float32_layouts_preserve_rounding_and_input_state(func, per_group, layout):
    grouped = quiet_fixture(per_group, ulps=1)
    values = install_layout(grouped, layout)
    before = f32_bits(values).copy()
    dtype_before, writeable_before = values.dtype, values.flags.writeable
    actual, routes, warns = compare(grouped, func)
    assert_native(routes)
    assert not warns
    assert_array_equal(f32_bits(values), before)
    assert values.dtype == dtype_before and values.flags.writeable == writeable_before
    assert not np.shares_memory(np.asarray(actual["flux"]), values)


def test_late_numeric_rejection_recomputes_reference_column_exactly_once(monkeypatch):
    grouped = fixture(per_group=3)
    grouped["flux"][-3:] = [0.0, np.finfo(np.float32).tiny, 0.0]
    expected, error, expected_warnings = capture(lambda: oracle(grouped, np.var))
    calls = []
    original = ColumnGroups.aggregate

    def counted(groups, function):
        calls.append((groups.parent_column.info.name, function))
        return original(groups, function)

    monkeypatch.setattr(ColumnGroups, "aggregate", counted)
    actual, actual_error, actual_warnings = capture(lambda: grouped.groups.aggregate(np.var))
    assert calls == [("flux", np.var)]
    assert actual_error == error and actual_warnings == expected_warnings
    assert_result(actual, expected, np.var)


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
def test_mixed_payload_routing_retains_reference_masks_units_and_dtype(cls, func):
    grouped = fixture(per_group=8)
    grouped["flux"].unit = None
    grouped = cls(grouped).group_by("id")
    values = np.asarray(grouped["flux"])
    grouped["wide"] = values.astype(np.float64)
    grouped["masked"] = reference.MaskedColumn(values.copy(), mask=np.arange(len(grouped)) % 8 == 3)
    grouped["quantity"] = values * u.Jy
    # QTable keeps Quantity; ordinary Table stores a unit-bearing Column, which
    # is itself a valid numeric payload. Both must retain reference construction.
    actual, routes, warns = compare(grouped, func)
    backends = routes_for_aggregate(routes)
    if cls is Table and NATIVE_VERSION and func in (np.min, np.max, np.std, np.var):
        assert backends == {"rust"}
    else:
        # Masked ordinary median or a QTable Quantity.
        assert "astropy" in backends
    if NATIVE_VERSION:
        assert "rust" in backends
    assert actual["flux"].dtype == np.dtype(np.float32)
    assert actual["wide"].dtype == np.dtype(np.float64)
    if func is np.median:
        # NumPy's reference partition warns that it ignores MaskedColumn masks.
        # compare() already requires exact warning categories/messages/counts.
        assert warns
    else:
        assert not warns


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda function: function.__name__)
def test_unsupported_string_omission_warning_is_exact(func):
    grouped = fixture(per_group=8)
    grouped["label"] = np.repeat("not numeric", len(grouped))
    actual, routes, warns = compare(grouped, func)
    assert "label" not in actual.colnames
    assert warns
    assert "astropy" in routes_for_aggregate(routes)


def test_custom_callback_column_groups_and_changed_state_stay_observable():
    grouped = fixture(per_group=8)
    calls = []

    def callback(values):
        calls.append((values.info.name, len(values), f32_bits(values).copy()))
        return np.median(values)

    expected = oracle(grouped, callback)
    expected_calls = calls.copy()
    calls.clear()
    with capture_dispatch() as routes:
        actual = grouped.groups.aggregate(callback)
    assert routes_for_aggregate(routes) == {"astropy"}
    assert len(calls) == len(expected_calls) == 128
    for actual_call, expected_call in zip(calls, expected_calls):
        assert actual_call[:2] == expected_call[:2]
        assert_array_equal(actual_call[2], expected_call[2])
    assert_result(actual, expected, np.median)

    with capture_dispatch() as column_routes:
        column_actual = grouped["flux"].info.groups.aggregate(np.median)
    assert not column_routes
    assert_column(column_actual, oracle(grouped, np.median)["flux"], np.median)
    grouped["flux"][:8] += np.float32(2)
    grouped.groups.indices[1] = 7
    compare(grouped, np.median)


@pytest.mark.parametrize("func", [np.sum, np.mean, np.add, functools.partial(np.std, ddof=1)])
def test_existing_ufuncs_and_nondefault_options_stay_reference(func):
    grouped = fixture(per_group=8)
    actual, routes, warns = compare(grouped, func)
    assert routes_for_aggregate(routes) == {"astropy"}


@pytest.mark.parametrize(
    "context", ["backend", "environment", "buffer_small", "buffer_large", "version", "error_policy"]
)
def test_backend_numpy_version_buffer_and_error_policy_guards(context, monkeypatch):
    grouped = fixture(per_group=129)
    if context == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    elif context == "buffer_small":
        np.setbufsize(16)
    elif context == "buffer_large":
        np.setbufsize(16384)
    elif context == "version":
        monkeypatch.setattr(np, "__version__", "unvalidated-version")
    elif context == "error_policy":
        np.seterr(under="raise")
    with use_backend("astropy" if context == "backend" else "auto"):
        actual, routes, warns = compare(grouped, np.std)
    assert routes_for_aggregate(routes) == {"astropy"}
    assert not warns


@pytest.mark.parametrize("mode", ["warn", "ignore", "raise", "call", "log"])
def test_numpy_warning_error_callbacks_and_logs_are_reference_owned(mode):
    grouped = fixture(per_group=3)
    grouped["flux"][-3:] = np.finfo(np.float32).max
    events = []

    class Recorder:
        def __call__(self, message, flag):
            events.append(("call", message, flag))

        def write(self, text):
            events.append(("log", text))

    np.seterrcall(Recorder())
    with np.errstate(over=mode, invalid=mode, under=mode):
        expected, error, expected_warnings = capture(lambda: oracle(grouped, np.std))
        expected_events = events.copy()
        events.clear()
        with capture_dispatch() as routes:
            actual, actual_error, actual_warnings = capture(
                lambda: grouped.groups.aggregate(np.std)
            )
    assert actual_error == error and actual_warnings == expected_warnings
    assert events == expected_events
    assert routes_for_aggregate(routes) == {"astropy"}
    if error is None:
        assert_result(actual, expected, np.std)


@pytest.mark.parametrize("groups,per_group", [(127, 4), (128, 4097)])
def test_float32_small_or_oversized_partition_retains_reference(groups, per_group):
    grouped = fixture(per_group=per_group, groups=groups)
    actual, routes, warns = compare(grouped, np.median)
    assert routes_for_aggregate(routes) == {"astropy"}
