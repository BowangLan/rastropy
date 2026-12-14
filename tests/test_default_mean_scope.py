"""Prepared203 genuine default-mean parity/guard obligations; Root executes."""

import contextvars
import threading
import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries, downsample
from astropy.utils.masked import Masked
from astropy.utils.masked.core import MaskedNDArray

from rastropy import _binning_pipeline as pipeline
from rastropy import _timeseries_scope as p


def captured(function, *args):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value, error = function(*args), None
        except Exception as failure:
            value, error = None, (type(failure), str(failure))
    return value, error, [(type(w.message), str(w.message), w.filename, w.lineno) for w in caught]


def same(actual, expected):
    assert type(actual) is type(expected) and actual.dtype == expected.dtype
    assert actual.shape == expected.shape and actual.strides == expected.strides
    assert actual.flags == expected.flags and type(actual.base) is type(expected.base)
    assert actual.tobytes() == expected.tobytes()
    if type(actual) is MaskedNDArray:
        assert actual.mask.tobytes() == expected.mask.tobytes()
        assert actual.unmasked.tobytes() == expected.unmasked.tobytes()


def source_data(dtype, mask):
    data = np.array([2, -0.0, 4, np.nan, 6, 8, np.nan, np.nan, -0.0, 3, 5, 7], dtype=dtype)
    if mask:
        data = Masked(data, mask=np.array([0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0], dtype=bool))
        # Root's actual masked inputs carry info; merely inspecting the genuine
        # getter must neither reject nor initialize/copy this existing state.
        data.info.description = "ordinary input info retained"
    return data, np.array([0, 1, 3, 6, 8, 9], dtype=np.intp)


def test_new_default_native_and_private_source_admission_are_mandatory():
    assert p._SOURCE_OK and p._runtime_supported() and p._numeric_policy()
    assert p._native_binding(*p._EXPECTED_DEFAULT_NATIVE)
    assert p.accelerate_downsampling().snapshot()["default_mean_enabled"] is False


@pytest.mark.parametrize("dtype", ["=f4", ">f4", "=f8", ">f8"])
@pytest.mark.parametrize("mask", [False, True])
def test_default_mean_full_bits_dtype_mask_info_and_ordinary_input_state(dtype, mask):
    data, starts = source_data(dtype, mask)
    before = data.tobytes(), starts.tobytes()
    mask_before = None if not mask else data.mask.tobytes()
    info_before = None if not mask else object.__getattribute__(data, "__dict__")["info"]
    expected = captured(p._EXPECTED_ORIGINAL, data, starts, p._DEFAULT_MEAN)
    with p.DownsamplingScope(default_mean=True) as owner:
        assert owner.installed
        actual = captured(downsample.reduceat, data, starts, p._DEFAULT_MEAN)
    assert actual[1:] == expected[1:] == (None, [])
    same(actual[0], expected[0])
    assert actual[0].dtype == np.dtype("f8")
    assert (data.tobytes(), starts.tobytes()) == before
    if mask:
        assert data.mask.tobytes() == mask_before
        assert object.__getattribute__(data, "__dict__")["info"] is info_before
    assert owner.snapshot()["default_mean_counts"]["accepted"] == 1
    assert owner.counts["accepted"] == 0 and owner.restored


@pytest.mark.parametrize("dtype,power", [(np.float32, 26), (np.float64, 55)])
@pytest.mark.parametrize("width", [1, 3, 8, 9, 129, 130, 8193])
def test_first_plus_tail_tree_and_singleton_negative_zero(dtype, power, width):
    values = np.zeros(width, dtype=dtype)
    if width == 1:
        values[0] = -0.0
    else:
        values[:3] = [2**power, -(2**power), 1]
    starts = np.array([0], dtype=np.intp)
    expected = p._EXPECTED_ORIGINAL(values, starts, p._DEFAULT_MEAN)
    with p.DownsamplingScope(default_mean=True) as owner:
        actual = downsample.reduceat(values, starts, p._DEFAULT_MEAN)
    same(actual, expected)
    assert owner.snapshot()["default_mean_counts"]["accepted"] == 1
    if width == 1:
        assert np.signbit(actual[0])


def test_custom_mask_getter_is_executed_only_by_original_once():
    calls = []

    class Callback(np.ndarray):
        @property
        def mask(self):
            calls.append("mask")
            raise ValueError("original getter failure")

    data = np.arange(3.0).view(Callback)
    starts = np.array([0], dtype=np.intp)
    expected = captured(p._EXPECTED_ORIGINAL, data, starts, p._DEFAULT_MEAN)
    assert calls == ["mask"]
    calls.clear()
    with p.DownsamplingScope(default_mean=True) as owner:
        actual = captured(downsample.reduceat, data, starts, p._DEFAULT_MEAN)
    assert actual[1:] == expected[1:] and calls == ["mask"]
    assert owner.default_mean_counts["native_attempts"] == 0


def test_custom_masked_unmasked_callback_rejected_before_extra_extraction():
    calls = []

    class Custom(MaskedNDArray):
        @property
        def unmasked(self):
            calls.append("unmasked")
            raise RuntimeError("genuine custom extraction")

    data = np.arange(3.0).view(Custom)
    data._mask = np.zeros(3, bool)
    starts = np.array([0], dtype=np.intp)
    expected = captured(p._EXPECTED_ORIGINAL, data, starts, p._DEFAULT_MEAN)
    calls.clear()
    with p.DownsamplingScope(default_mean=True) as owner:
        actual = captured(downsample.reduceat, data, starts, p._DEFAULT_MEAN)
    assert actual[1:] == expected[1:] and calls == ["unmasked"]
    assert owner.default_mean_counts["native_attempts"] == 0


@pytest.mark.parametrize("starts", [[], [0, 0], [1], [0, 3], [2, 0]])
def test_unsupported_partition_or_empty_preserves_original_failure_or_result(starts):
    data = np.array([2.0, -0.0, 4.0])
    indices = np.array(starts, dtype=np.intp)
    expected = captured(p._EXPECTED_ORIGINAL, data, indices, p._DEFAULT_MEAN)
    with p.DownsamplingScope(default_mean=True) as owner:
        actual = captured(downsample.reduceat, data, indices, p._DEFAULT_MEAN)
    assert actual[1:] == expected[1:]
    if expected[0] is not None:
        same(actual[0], expected[0])
    assert owner.default_mean_counts["accepted"] == 0


def test_integer_column_and_public_legacy_scope_keep_original_default():
    from astropy.table import Column

    for data in (np.arange(6.0), Column(np.arange(6, dtype=np.int64))):
        starts = np.array([0, 3], dtype=np.intp)
        expected = p._EXPECTED_ORIGINAL(data, starts, p._DEFAULT_MEAN)
        with p.accelerate_downsampling() as owner:
            actual = downsample.reduceat(data, starts, p._DEFAULT_MEAN)
        same(actual, expected)
        assert owner.snapshot()["default_mean_enabled"] is False
        assert owner.default_mean_counts["native_attempts"] == 0
    with p.DownsamplingScope(default_mean=True) as owner:
        actual = downsample.reduceat(Column(np.arange(6, dtype=np.int64)), starts, p._DEFAULT_MEAN)
    assert owner.default_mean_counts["native_attempts"] == 0


@pytest.mark.parametrize("flag", [None, 0, 1, "yes", np.bool_(True)])
def test_private_flags_require_actual_bool(flag):
    with pytest.raises(TypeError):
        p.DownsamplingScope(default_mean=flag)
    with pytest.raises(TypeError):
        pipeline.accelerate_binning_pipeline(mean=flag)


def table():
    value = TimeSeries(time=Time(2451545.0, np.arange(512) / 86400.0, format="jd", scale="tdb"))
    value["flux"] = (np.arange(512, dtype=np.float32) % 17) * u.electron / u.s
    return value


def test_compound_pipeline_owns_actual_default_reduction_and_restores_both():
    data = table()
    expected = downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
    code, helper = downsample.aggregate_downsample.__code__, downsample.reduceat
    with pipeline.accelerate_binning_pipeline() as owner:
        actual = downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
        assert p._ACTIVE is owner.reduction_owner
    assert downsample.aggregate_downsample.__code__ is code and downsample.reduceat is helper
    same(actual["flux"].value, expected["flux"].value)
    observed = owner.snapshot()
    assert observed["reduction"]["route"] == "fresh_owner"
    assert observed["reduction_counts_delta"]["default_mean_accepted"] == 1
    assert observed["reduction_scope_installed_by_this_owner"] is True
    assert observed["reduction"]["after"]["restored"] and owner.restored


def test_existing_outer_owner_is_attached_without_configuration_mutation():
    data = table()
    with p.accelerate_downsampling() as outer:
        with pipeline.accelerate_binning_pipeline() as owner:
            downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
        assert p._ACTIVE is outer and outer.active
        assert owner.reduction_owner is outer and outer.default_mean is False
        assert owner.snapshot()["reduction"]["route"] == "reused_owner"
        assert owner.snapshot()["reduction_counts_delta"]["default_mean_accepted"] == 0
    assert outer.restored and owner.restored


def test_mean_false_does_not_install_reducer_and_foreign_code_not_authenticated():
    data = table()
    helper, code = downsample.reduceat, downsample.aggregate_downsample.__code__
    with pipeline.accelerate_binning_pipeline(mean=False) as owner:
        assert downsample.reduceat is helper and owner.reduction_owner is None
        downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
    assert downsample.aggregate_downsample.__code__ is code
    with p.DownsamplingScope(default_mean=True) as scope:
        foreign = code.replace(co_name="not_the_owned_pipeline")
        try:
            downsample.aggregate_downsample.__code__ = foreign
            result = downsample.reduceat(
                np.array([1.0, 2.0]), np.array([0], dtype=np.intp), p._DEFAULT_MEAN
            )
        finally:
            downsample.aggregate_downsample.__code__ = code
    assert result[0] == 1.5 and scope.default_mean_counts["native_attempts"] == 0


def test_original_body_exception_wins_over_owned_reducer_cleanup_drift():
    code, helper = downsample.aggregate_downsample.__code__, downsample.reduceat
    with pytest.raises(ValueError, match="body takes precedence"):
        with pipeline.accelerate_binning_pipeline() as owner:
            downsample.reduceat = lambda *args: None
            raise ValueError("body takes precedence")
    assert downsample.aggregate_downsample.__code__ is code and downsample.reduceat is helper
    assert owner.issues and owner.reduction_owner.issues


def test_foreign_context_and_thread_do_not_use_native_default():
    values, starts = np.arange(9.0), np.array([0, 3, 6], dtype=np.intp)
    expected = p._EXPECTED_ORIGINAL(values, starts, p._DEFAULT_MEAN)
    outputs = []
    with pipeline.accelerate_binning_pipeline() as owner:
        outputs.append(
            contextvars.Context().run(downsample.reduceat, values, starts, p._DEFAULT_MEAN)
        )
        worker = threading.Thread(
            target=lambda: outputs.append(downsample.reduceat(values, starts, p._DEFAULT_MEAN))
        )
        worker.start()
        worker.join(10)
        assert not worker.is_alive()
    assert len(outputs) == 2
    for output in outputs:
        same(output, expected)
    assert owner.snapshot()["reduction_counts_delta"]["default_mean_attempts"] == 0


@pytest.mark.parametrize("binding", ["get_data_and_mask", "add", "isnan", "diff", "maximum"])
def test_displaced_original_binding_drift_forwards_original_once(binding, monkeypatch):
    values, starts = np.arange(6.0), np.array([0, 3], dtype=np.intp)
    calls = []
    if binding == "get_data_and_mask":
        genuine = downsample.get_data_and_mask

        def counted(*args, **kwargs):
            calls.append(binding)
            return genuine(*args, **kwargs)

        with p.DownsamplingScope(default_mean=True) as owner:
            monkeypatch.setattr(downsample, binding, counted)
            actual = downsample.reduceat(values, starts, p._DEFAULT_MEAN)
        assert calls == [binding] and owner.default_mean_counts["native_attempts"] == 0
        assert actual.shape == (2,)
    else:
        genuine = getattr(np, binding)

        def replaced(*args, **kwargs):
            calls.append(binding)
            return genuine(*args, **kwargs)

        # add needs its real reduceat capability, but no global NumPy operation
        # should be hidden by the private native shortcut after displacement.
        if binding == "add":
            replaced.reduceat = genuine.reduceat
        with p.DownsamplingScope(default_mean=True) as owner:
            monkeypatch.setattr(np, binding, replaced)
            downsample.reduceat(values, starts, p._DEFAULT_MEAN)
        assert owner.default_mean_counts["native_attempts"] == 0
        if binding != "add":
            assert calls == [binding]


@pytest.mark.parametrize("policy", ["disable", "backend", "seterr", "trace"])
def test_default_pipeline_passive_runtime_policies(policy, monkeypatch):
    import sys
    from contextlib import nullcontext

    from rastropy import use_backend

    data = table()
    expected = downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
    owner = pipeline.accelerate_binning_pipeline()
    context = nullcontext()
    if policy == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    elif policy == "backend":
        context = use_backend("astropy")
    elif policy == "seterr":
        context = np.errstate(invalid="raise")
    else:
        monkeypatch.setattr(sys, "gettrace", lambda: object())
    with context, owner:
        actual = downsample.aggregate_downsample(data, time_bin_size=8 * u.s)
    same(actual["flux"].value, expected["flux"].value)
    assert owner.snapshot()["reduction_counts_delta"]["default_mean_attempts"] == 0
