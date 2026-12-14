"""SOURCE ONLY: future integration tests; no passes are claimed by Proposal67.

Require the separately built 0.12 candidate. Missing ABI is a failure, not a skip.
Names ending67 are the staged Python helper names; integration may rename them.
The existing 0.11 suite, including its old native validation tests, stays intact.
"""

import warnings

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import units as cu
from numpy.testing import assert_allclose, assert_array_equal

from rastropy import _native
from rastropy import cosmology as fast
from rastropy._config import capture_dispatch, use_backend

NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
N = 4096


@pytest.fixture(autouse=True)
def candidate_required(monkeypatch):
    assert callable(getattr(_native, "flcdm_zero_tail_integrals", None)), "build new separate ABI"
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with use_backend("auto"):
        yield


def raw_arguments(model, left, right, lookback=False):
    info = model._nu_info
    if info.has_massive_nu:
        gamma, neff, massless = model.Ogamma0, info.neff_per_nu, info.n_massless_nu
        nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
    else:
        gamma, neff, massless = model.Ogamma0 + model.Onu0, 0.0, 0
        nu_y = np.empty(0, dtype=np.float64)
    return [
        np.require(left, dtype=np.float64, requirements=["C", "A"]),
        np.require(right, dtype=np.float64, requirements=["C", "A"]),
        float(model.Om0),
        float(model.Ode0),
        float(gamma),
        float(neff),
        massless,
        nu_y,
        fast._NODES,
        fast._WEIGHTS,
        lookback,
        list(fast._realization_integral_key(model)),
        True,
    ]


def assert_quantity(actual, expected):
    assert type(actual) is type(expected)
    assert actual.unit == expected.unit
    assert actual.shape == expected.shape and actual.dtype == expected.dtype
    assert actual.value.flags.c_contiguous == expected.value.flags.c_contiguous
    assert actual.value.flags.writeable == expected.value.flags.writeable
    assert_array_equal(np.isfinite(actual.value), np.isfinite(expected.value))
    assert_array_equal(actual.value == 0, expected.value == 0)
    assert_array_equal(np.signbit(actual.value), np.signbit(expected.value))
    assert_allclose(actual.value, expected.value, rtol=2e-11, atol=2e-8)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("method", ("comoving_distance", "lookback_time", "age"))
def test_dense_public_all_eight_models_includes_seam_and_maximum(name, method, monkeypatch):
    z = np.linspace(0.0, 6.0, N)
    z[:7] = [0.0, -0.0, np.nextafter(4.0, 0.0), 4.0, np.nextafter(4.0, np.inf), 6.0, 1e-15]
    before = z.tobytes(), z.shape, z.strides, z.flags.writeable
    original = _native.flcdm_zero_tail_integrals
    calls = []

    def observed(*args):
        result = original(*args)
        calls.append(result)
        return result

    monkeypatch.setattr(_native, "flcdm_zero_tail_integrals", observed)
    with warnings.catch_warnings(record=True) as rw:
        warnings.simplefilter("always")
        expected = getattr(getattr(reference, name), method)(z)
    with warnings.catch_warnings(record=True) as fw:
        warnings.simplefilter("always")
        actual = getattr(getattr(fast, name), method)(z)
    assert [(w.category, str(w.message)) for w in fw] == [(w.category, str(w.message)) for w in rw]
    assert_quantity(actual, expected)
    assert before == (z.tobytes(), z.shape, z.strides, z.flags.writeable)
    assert len(calls) == 1 and calls[0] is not None


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("lookback", (False, True))
def test_native_mixed_rows_preserve_all_old_low_bits_in_original_lane_positions(name, lookback):
    model = getattr(fast, name)
    left = np.resize([0.0, 1.0, 0.0, 0.0, 3.0, 1.0, -0.0, 6.0], N)
    right = np.resize(
        [4.0, 2.0, 4.5, np.nextafter(0.0, 1.0), 0.25, np.nextafter(1.0, np.inf), -0.0, 0.0], N
    )
    args = raw_arguments(model, left, right, lookback)
    actual, counts = _native.flcdm_zero_tail_integrals(*args)
    low = (left <= 4.0) & (right <= 4.0)
    old_left, old_right = left.copy(), right.copy()
    old_left[~low] = old_right[~low] = 0.0
    # Keep N>=4096 and every lane position. Compacting the low subset would
    # accidentally test the old size fallback rather than the old fitted path.
    old_args = raw_arguments(model, old_left, old_right, lookback)
    old, _ = _native.flcdm_realization_integrals(*old_args)
    assert_array_equal(actual[low].view(np.uint64), old[low].view(np.uint64))
    assert counts["rows"] == N
    assert counts["masked_high_rows"] == counts["accepted_tail_rows"] == int((~low).sum())
    assert counts["invalid_tail_rows"] == 0
    assert counts["equal_rows"] == int((left == right).sum())
    assert counts["equal_rows"] + counts["quadrature_rows"] + counts["chebyshev_rows"] == N
    assert not counts["masked_execution_counters_exposed_as_caller_counts"]
    base = counts["base_masked_call"]
    assert base["rows"] == N
    # Placeholder equality belongs to base_masked_call, never true caller equality.
    assert base["equal_rows"] == int((left == right).sum()) + int((~low).sum())
    assert_array_equal(np.signbit(actual), np.signbit(right - left))


@pytest.mark.parametrize("size", (31, 32, 4095, 4096, 4097, 4098, 4099))
@pytest.mark.parametrize("high", (False, True))
def test_conversion_threshold_and_exactly_one_guard_conversion(size, high, monkeypatch):
    z = np.full(size, 5.0 if high else 4.0)
    original = fast._aszarr
    seen = []

    def observed(value):
        seen.append(value)
        return original(value)

    monkeypatch.setattr(fast, "_aszarr", observed)
    endpoints, key = fast.Planck18._native_endpoints_tail67(0.0, z)
    assert len(seen) == 2 and seen[0] == 0.0 and seen[1] is z
    assert (endpoints is not None) == (size >= (N if high else 32))
    assert bool(key) == (high and size >= N)


def test_noncanonical_selector_uses_old_guard_once_and_never_new_converter(monkeypatch):
    model = fast.Planck18.clone(H0=70)
    z = np.full(N, 5.0)
    old = fast.FlatLambdaCDM._native_redshifts
    calls = []

    def observed(left, right):
        calls.append((left, right))
        return old(left, right)

    def forbidden(*args):
        pytest.fail("noncanonical model must retain unchanged old guard")

    monkeypatch.setattr(fast.FlatLambdaCDM, "_native_redshifts", staticmethod(observed))
    monkeypatch.setattr(fast.FlatLambdaCDM, "_native_redshifts_tail67", staticmethod(forbidden))
    assert model._native_endpoints_tail67(0.0, z) == (None, ())
    assert len(calls) == 1 and calls[0][1] is z


@pytest.mark.parametrize("left,right", ((0.0, 6.0), (6.0, -0.0), (0.0, np.nextafter(4.0, np.inf))))
def test_high_zero_anchor_admission_includes_reverse_and_signed_zero(left, right):
    endpoints, key = fast.Planck18._native_endpoints_tail67(np.full(N, left), np.full(N, right))
    assert endpoints is not None and len(key) == 7


@pytest.mark.parametrize(
    "left,right",
    (
        (1.0, 5.0),
        (5.0, 5.0),
        (0.0, np.nextafter(6.0, np.inf)),
        (-1.0, 5.0),
        (0.0, np.inf),
        (0.0, np.nan),
    ),
)
def test_unsupported_high_domain_declines_instead_of_partial_rows(left, right):
    assert fast.Planck18._native_endpoints_tail67(np.full(N, left), np.full(N, right)) == (None, ())


@pytest.mark.parametrize("method", ("comoving_distance", "lookback_time", "age"))
def test_native_none_declines_whole_public_call_before_rust_event_or_age_anchor(
    method, monkeypatch
):
    z = np.linspace(0.0, 6.0, N)
    expected = getattr(reference.Planck18, method)(z)
    monkeypatch.setattr(_native, "flcdm_zero_tail_integrals", lambda *args: None)
    age_calls = []
    original = fast._ReferenceFlatLambdaCDM._integral_age

    def observed(self, values):
        age_calls.append(values)
        return original(self, values)

    monkeypatch.setattr(fast._ReferenceFlatLambdaCDM, "_integral_age", observed)
    with capture_dispatch() as dispatch:
        actual = getattr(fast.Planck18, method)(z)
    assert_quantity(actual, expected)
    assert all(key[1] != "rust" for key in dispatch)
    assert not any(key[0].endswith(".anchor") for key in dispatch)
    if method == "age":
        assert len(age_calls) == 1 and age_calls[0] is z
    else:
        assert not age_calls


@pytest.mark.parametrize("method", ("comoving_distance", "lookback_time", "age"))
def test_unexpected_native_errors_propagate_without_reference_retry(method, monkeypatch):
    failure = RuntimeError("sentinel ABI error")

    def raised(*args):
        raise failure

    monkeypatch.setattr(_native, "flcdm_zero_tail_integrals", raised)
    with capture_dispatch() as dispatch, pytest.raises(RuntimeError) as caught:
        getattr(fast.Planck18, method)(np.full(N, 5.0))
    assert caught.value is failure
    assert not dispatch


@pytest.mark.parametrize("index", (2, 3, 4, 5, 6, 7, 11))
def test_raw_key_alone_cannot_validate_modified_normalized_model_fields(index):
    args = raw_arguments(fast.Planck18, np.zeros(N), np.full(N, 5.0))
    if index == 7:
        assert args[7].size > 0
        args[7] = args[7].copy()
        args[7][0] = np.nextafter(args[7][0], np.inf)
    elif index == 11:
        args[11] = args[11].copy()
        args[11][0] = np.nextafter(args[11][0], np.inf)
    elif index == 6:
        args[6] += 1
    else:
        args[index] = np.nextafter(args[index], np.inf)
    assert _native.flcdm_zero_tail_integrals(*args) is None


@pytest.mark.parametrize("mutation", ("small", "disabled", "nonzero_high", "beyond_six"))
def test_raw_semantic_declines_are_none(mutation):
    args = raw_arguments(fast.Planck18, np.zeros(N), np.full(N, 5.0))
    if mutation == "small":
        args[:2] = [x[: N - 1].copy() for x in args[:2]]
    elif mutation == "disabled":
        args[12] = False
    elif mutation == "nonzero_high":
        args[0] = np.ones(N)
    else:
        args[1] = np.full(N, np.nextafter(6.0, np.inf))
    assert _native.flcdm_zero_tail_integrals(*args) is None


def test_old_native_13arg_high_domain_failure_remains_exact():
    args = raw_arguments(fast.Planck18, np.zeros(N), np.full(N, 5.0))
    with pytest.raises(ValueError) as caught:
        _native.flcdm_realization_integrals(*args)
    assert str(caught.value) == "outside native FlatLambdaCDM quadrature domain"


@pytest.mark.parametrize(
    "kind", ("dtype", "dimension", "unaligned", "strided", "shape", "quadrature")
)
def test_raw_structural_failure_is_not_hidden_by_semantic_decline(kind):
    args = raw_arguments(fast.Planck18, np.zeros(N), np.full(N, 5.0))
    args[12] = False  # structural validation must still run before this decline
    exception, message = ValueError, None
    if kind == "dtype":
        args[0] = args[0].astype(np.float32)
        exception = TypeError
    elif kind == "dimension":
        args[0] = args[0].reshape(64, 64)
        exception = TypeError
    elif kind == "unaligned":
        storage = np.empty(args[0].nbytes + 1, dtype=np.uint8)
        unaligned = np.ndarray(args[0].shape, dtype=np.float64, buffer=storage, offset=1)
        unaligned[:] = args[0]
        args[0] = unaligned
        message = "native arrays must be aligned"
    elif kind == "strided":
        args[0] = np.zeros(N * 2)[::2]
        exception, message = TypeError, "The given array is not contiguous"
    elif kind == "shape":
        args[1] = args[1][:-1].copy()
        message = "incompatible quadrature arrays"
    else:
        args[8] = args[8].copy()
        args[8][0] = np.nan
    with pytest.raises(exception) as caught:
        _native.flcdm_zero_tail_integrals(*args)
    if message is not None:
        assert str(caught.value) == message


@pytest.mark.parametrize("method", ("comoving_distance", "lookback_time", "age"))
@pytest.mark.parametrize(
    "kind",
    (
        "contiguous",
        "fortran",
        "broadcast",
        "transposed",
        "strided2d",
        "strided",
        "redshift",
        "dimensionless",
    ),
)
def test_extended_public_quantity_layout_and_input_flags(kind, method, monkeypatch):
    base = np.linspace(0.0, 6.0, N).reshape(64, 64)
    if kind == "contiguous":
        z = base.copy()
    elif kind == "fortran":
        z = np.asfortranarray(base)
    elif kind == "transposed":
        z = base.T
    elif kind == "strided2d":
        z = np.linspace(0.0, 6.0, N * 4).reshape(128, 128)[::2, ::2]
    elif kind == "strided":
        z = np.linspace(0.0, 6.0, N * 2)[::2]
    else:
        z = np.broadcast_to(np.linspace(0.0, 6.0, 64), (64, 64))
        if kind == "redshift":
            z = z * cu.redshift
        elif kind == "dimensionless":
            z = z * u.dimensionless_unscaled
    names = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
    before = (
        np.asarray(z).tobytes(),
        z.shape,
        z.strides,
        {name: bool(z.flags[name]) for name in names},
    )
    with warnings.catch_warnings(record=True) as rw:
        warnings.simplefilter("always")
        expected = getattr(reference.Planck18, method)(z)
    native_calls = []
    original = _native.flcdm_zero_tail_integrals

    def observed(*args):
        result = original(*args)
        native_calls.append(result)
        return result

    monkeypatch.setattr(_native, "flcdm_zero_tail_integrals", observed)
    with warnings.catch_warnings(record=True) as fw, capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        actual = getattr(fast.Planck18, method)(z)
    assert_quantity(actual, expected)
    assert actual.value.flags.f_contiguous == expected.value.flags.f_contiguous
    assert [(w.category, str(w.message)) for w in fw] == [(w.category, str(w.message)) for w in rw]
    assert before == (
        np.asarray(z).tobytes(),
        z.shape,
        z.strides,
        {name: bool(z.flags[name]) for name in names},
    )
    assert dispatch
    if z.ndim > 1:
        assert_array_equal(actual.value.view(np.uint64), expected.value.view(np.uint64))
        assert actual.value.strides == expected.value.strides
        assert {name: bool(actual.value.flags[name]) for name in names} == {
            name: bool(expected.value.flags[name]) for name in names
        }
        assert not native_calls
        assert all(key[1] == "astropy" for key in dispatch)
        assert not any(key[0].endswith(".anchor") for key in dispatch)
    else:
        assert len(native_calls) == 1 and native_calls[0] is not None
        assert any(key[1] == "rust" for key in dispatch)


def test_age_anchor_is_per_call_and_follows_successful_high_native_attempt(monkeypatch):
    events = []
    raw = _native.flcdm_zero_tail_integrals
    anchor = fast._ReferenceFlatLambdaCDM._integral_age

    def native_observed(*args):
        events.append("native")
        return raw(*args)

    def anchor_observed(self, values):
        assert np.ndim(values) == 0 and float(values) == 0.0
        events.append("anchor")
        return anchor(self, values)

    monkeypatch.setattr(_native, "flcdm_zero_tail_integrals", native_observed)
    monkeypatch.setattr(fast._ReferenceFlatLambdaCDM, "_integral_age", anchor_observed)
    z = np.full(N, 5.0)
    with capture_dispatch() as dispatch:
        first, second = fast.Planck18.age(z), fast.Planck18.age(z)
    assert events == ["native", "anchor", "native", "anchor"]
    assert_array_equal(first.value.view(np.uint64), second.value.view(np.uint64))
    event = ("cosmology.FlatLambdaCDM.age.anchor", "astropy", "reference scalar age(0)")
    assert dispatch[event] == 2


@pytest.mark.parametrize("shape", ((2, 16), (64, 64)))
@pytest.mark.parametrize(
    "kind", ("broadcast", "fortran", "transposed", "strided", "redshift", "dimensionless")
)
@pytest.mark.parametrize(
    "model_kind,method",
    [("canonical", method) for method in ("comoving_distance", "lookback_time", "age")]
    + [("noncanonical", method) for method in ("comoving_distance", "lookback_time", "age")]
    + [("flatw", "comoving_distance")],
)
def test_low_multidimensional_cosmology_uses_whole_reference_layout(
    shape, kind, model_kind, method, monkeypatch
):
    if model_kind == "canonical":
        actual_model, expected_model = fast.Planck18, reference.Planck18
    elif model_kind == "noncanonical":
        actual_model = fast.Planck18.clone(H0=70)
        expected_model = reference.Planck18.clone(H0=70)
    else:
        actual_model = fast.FlatwCDM(H0=70, Om0=0.3, w0=-0.9)
        expected_model = reference.FlatwCDM(H0=70, Om0=0.3, w0=-0.9)
    size = int(np.prod(shape))
    if kind == "fortran":
        z = np.asfortranarray(np.linspace(0.0, 4.0, size).reshape(shape))
    elif kind == "transposed":
        z = np.linspace(0.0, 4.0, size).reshape(shape).T
    elif kind == "strided":
        z = np.linspace(0.0, 4.0, size * 4).reshape(shape[0] * 2, shape[1] * 2)[::2, ::2]
    else:
        z = np.broadcast_to(np.linspace(0.0, 4.0, shape[1]), shape)
        if kind == "redshift":
            z = z * cu.redshift
        elif kind == "dimensionless":
            z = z * u.dimensionless_unscaled
    names = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
    before = (
        np.asarray(z).tobytes(),
        z.shape,
        z.strides,
        {name: bool(z.flags[name]) for name in names},
    )
    with warnings.catch_warnings(record=True) as rw:
        warnings.simplefilter("always")
        expected = getattr(expected_model, method)(z)

    def forbidden(*args):
        pytest.fail("multidimensional cosmology must delegate before any native integral")

    for entry in (
        "flcdm_integrals",
        "flcdm_realization_integrals",
        "flcdm_zero_tail_integrals",
        "wcdm_interval_integrals",
    ):
        monkeypatch.setattr(_native, entry, forbidden)
    with warnings.catch_warnings(record=True) as fw, capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        actual = getattr(actual_model, method)(z)
    assert_quantity(actual, expected)
    assert_array_equal(actual.value.view(np.uint64), expected.value.view(np.uint64))
    assert actual.value.strides == expected.value.strides
    assert {name: bool(actual.value.flags[name]) for name in names} == {
        name: bool(expected.value.flags[name]) for name in names
    }
    assert [(w.category, str(w.message)) for w in fw] == [(w.category, str(w.message)) for w in rw]
    assert before == (
        np.asarray(z).tobytes(),
        z.shape,
        z.strides,
        {name: bool(z.flags[name]) for name in names},
    )
    assert dispatch and all(key[1] == "astropy" for key in dispatch)
    assert not any(key[0].endswith(".anchor") for key in dispatch)
