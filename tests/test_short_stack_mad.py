"""Original Astropy oracle, exact raw bits, no tolerance or rewritten reference."""

import ctypes
import itertools
import platform
import sys
import unittest
import warnings
from unittest.mock import patch

import astropy
import numpy as np
import pytest
from astropy import units as u
from astropy.stats import median_absolute_deviation as original

from rastropy import stats as candidate
from rastropy._config import capture_dispatch, use_backend


def audited_versions():
    return np.__version__ == "2.5.5" and astropy.__version__ == "7.2.4"


def audited_native_available():
    return audited_versions() and candidate._native.short_stack_fp_supported()


def numpy_control(data):
    center = np.median(data, axis=0)
    return np.median(np.abs(data - center[None, :, :]), axis=0)


def observed(function, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = function(*args, **kwargs)
            error = None
        except Exception as exc:
            value = None
            error = (type(exc), str(exc))
    return value, [(type(w.message), str(w.message)) for w in caught], error


def state(array):
    return (
        (array.value if isinstance(array, u.Quantity) else array).tobytes(),
        array.dtype,
        array.shape,
        array.strides,
        array.flags.writeable,
        array.flags.c_contiguous,
        array.flags.f_contiguous,
    )


class ExactMadTests(unittest.TestCase):
    def assert_same(self, expected, actual):
        self.assertIs(type(actual), type(expected))
        self.assertEqual(actual.dtype, expected.dtype)
        self.assertEqual(actual.dtype.str, expected.dtype.str)
        self.assertEqual(actual.dtype.metadata, expected.dtype.metadata)
        self.assertEqual(
            actual.dtype is np.dtype(np.float64), expected.dtype is np.dtype(np.float64)
        )
        self.assertEqual(actual.shape, expected.shape)
        self.assertEqual(actual.strides, expected.strides)
        self.assertEqual(actual.tobytes(), expected.tobytes())
        self.assertEqual(actual.flags.owndata, expected.flags.owndata)
        self.assertEqual(actual.flags.writeable, expected.flags.writeable)
        self.assertEqual(actual.base is None, expected.base is None)
        left, right = actual.base, expected.base
        while right is not None:
            self.assertIs(type(left), type(right))
            self.assertEqual(state(left), state(right))
            self.assertEqual(left.flags.owndata, right.flags.owndata)
            self.assertEqual(left.base is None, right.base is None)
            left, right = left.base, right.base

    def compare(self, array, route="rust", **kwargs):
        if route == "rust" and not audited_native_available():
            route = "astropy"
        before = state(array)
        expected, reference_warnings, reference_error = observed(original, array, **kwargs)
        with capture_dispatch() as routes:
            actual, actual_warnings, actual_error = observed(
                candidate.median_absolute_deviation, array, **kwargs
            )
        self.assertEqual(actual_error, reference_error)
        self.assertEqual(actual_warnings, reference_warnings)
        self.assertEqual(state(array), before)
        self.assertEqual(sum(routes.values()), 1)
        self.assertEqual(next(iter(routes))[1], route)
        if reference_error is None:
            self.assertEqual(actual.dtype is array.dtype, expected.dtype is array.dtype)
            if isinstance(expected, np.ma.MaskedArray):
                self.assertIs(type(actual), type(expected))
                self.assertEqual(actual.data.tobytes(), expected.data.tobytes())
                np.testing.assert_array_equal(actual.mask, expected.mask)
                self.assertEqual(actual.fill_value, expected.fill_value)
            elif isinstance(expected, u.Quantity):
                self.assertIs(type(actual), type(expected))
                self.assertEqual(actual.unit, expected.unit)
                self.assertEqual(actual.value.tobytes(), expected.value.tobytes())
            else:
                self.assert_same(expected, actual)
            if route == "rust":
                self.assert_same(numpy_control(array), actual)
        return actual

    def test_runtime_release_and_version_admission(self):
        self.assertFalse(candidate._native.build_info()["debug_assertions"])
        self.assertIs(type(candidate._native.short_stack_fp_supported()), bool)

    def test_shapes_empty_and_real_native_call(self):
        rng = np.random.default_rng(20261207)
        native = candidate._native.short_stack_mad_axis0
        for frames, shape in itertools.product((3, 6), ((1, 1), (7, 13), (1, 17), (0, 9), (4, 0))):
            array = rng.normal(size=(frames, *shape))
            with patch.object(candidate._native, "short_stack_mad_axis0", wraps=native) as called:
                result = self.compare(array, route="rust" if array.size else "astropy", axis=0)
            if array.size and audited_versions():
                called.assert_called_once_with(array)
            else:
                called.assert_not_called()
                if not array.size and candidate._native.short_stack_fp_supported():
                    self.assert_same(original(array, axis=0), native(array))
            self.assertFalse(np.shares_memory(result, array))
            self.assert_same(numpy_control(array), result)

    def test_exact_axis_tuple_matches_native_axis0(self):
        rng = np.random.default_rng(20261208)
        for frames in (3, 6):
            array = rng.normal(size=(frames, 11, 17))
            actual = self.compare(array, axis=(0,))
            self.assert_same(original(array, axis=0), actual)

    def test_empty_unaligned_is_reference_fallback_before_native(self):
        raw = np.empty(1, dtype=np.uint8)
        array = np.ndarray((3, 0, 9), dtype=float, buffer=raw, offset=1)
        self.assertNotEqual(array.ctypes.data % 8, 0)
        native = candidate._native.short_stack_mad_axis0
        with patch.object(candidate._native, "short_stack_mad_axis0", wraps=native) as called:
            self.compare(array, route="astropy", axis=0)
        called.assert_not_called()
        with self.assertRaisesRegex(ValueError, "aligned"):
            native(array)

    def test_randomized_continuous_scales(self):
        rng = np.random.default_rng(705360)
        for frames, exponent in itertools.product((3, 6), (-300, -120, -20, -1, 0, 4, 8)):
            for repeat in range(4):
                with self.subTest(frames=frames, exponent=exponent, repeat=repeat):
                    array = rng.uniform(-1, 1, (frames, 11, 19)) * 10.0**exponent
                    self.compare(array, axis=0)

    def test_randomized_ieee_normal_and_subnormal_values(self):
        rng = np.random.default_rng(77571)
        for frames in (3, 6):
            for _ in range(12):
                signs = rng.integers(0, 2, (frames, 13, 17), dtype=np.uint64) << np.uint64(63)
                exponents = rng.integers(0, 1052, signs.shape, dtype=np.uint64) << np.uint64(52)
                fraction = rng.integers(0, 2**52, signs.shape, dtype=np.uint64)
                array = (signs | exponents | fraction).view(np.float64)
                self.compare(array, axis=0)

    def test_ties_constants_and_permutations(self):
        for frames in (3, 6):
            for scalar in (0.0, 0.1, 17.3, -13.7, 1e9, -1e9, np.finfo(float).tiny):
                self.compare(np.full((frames, 3, 5), scalar), axis=0)
            rows = [(0.0, 1.0, 4.0)] if frames == 3 else [(0.0, 0.0, 1.0, 1.0, 4.0, 4.0)]
            for row in rows:
                for perm in sorted(set(itertools.permutations(row))):
                    self.compare(np.array(perm).reshape(frames, 1, 1), axis=0)

    def test_subnormal_rounding_and_cancellation(self):
        tiny = np.nextafter(0.0, 1.0)
        for frames in (3, 6):
            values = np.arange(-frames, frames + 1, dtype=float) * tiny
            rng = np.random.default_rng(frames)
            array = rng.choice(values, size=(frames, 23, 29))
            # Fixture generation selects +0; input -0 is separately rejected.
            array[array == 0] = 0.0
            self.compare(array, axis=0)
            normals = np.array(
                [
                    np.finfo(float).tiny,
                    -np.finfo(float).tiny,
                    np.nextafter(np.finfo(float).tiny, np.inf),
                ]
            )
            array = rng.choice(normals, size=(frames, 7, 11))
            self.compare(array, axis=0)

    def test_medium_memory_frame_major_mapping(self):
        rng = np.random.default_rng(2148)
        array = rng.normal(1000, 50, (6, 64, 257))
        result = self.compare(array, axis=0)
        self.assert_same(numpy_control(array), result)

    def test_input_readonly_and_output_independent(self):
        array = np.arange(6 * 9 * 7, dtype=float).reshape(6, 9, 7)
        array.flags.writeable = False
        result = self.compare(array, axis=0)
        expected = result.copy()
        result[:] = 44.0
        second = candidate.median_absolute_deviation(array, axis=0)
        self.assert_same(expected, second)
        self.assertFalse(np.shares_memory(result, second))
        array.flags.writeable = True
        array += 99.0
        np.testing.assert_array_equal(second, expected)

    def test_negative_zero_is_explicitly_not_native(self):
        for frames in (3, 6):
            for bits in range(1, 1 << frames):
                array = np.zeros((frames, 1, 1))
                for i in range(frames):
                    if bits & (1 << i):
                        array[i, 0, 0] = -0.0
                self.assertIsNone(candidate._native.short_stack_mad_axis0(array))
                self.compare(array, route="astropy", axis=0)

    def test_finite_domain_boundary(self):
        for frames in (3, 6):
            array = np.linspace(-1e9, 1e9, frames).reshape(frames, 1, 1)
            self.compare(array, axis=0)
            for bad in (
                np.nextafter(1e9, np.inf),
                np.nextafter(-1e9, -np.inf),
                np.nan,
                np.inf,
                -np.inf,
                1e308,
            ):
                invalid = array.copy()
                invalid[0, 0, 0] = bad
                self.assertIsNone(candidate._native.short_stack_mad_axis0(invalid))
                self.compare(invalid, route="astropy", axis=0)

    def test_layout_and_endian_fallbacks(self):
        array = np.arange(6 * 5 * 7, dtype=float).reshape(6, 5, 7)
        cases = [
            array[::-1],
            array[:, :, ::-1],
            array[:, ::2],
            np.asfortranarray(array),
            array.astype(">f8"),
        ]
        raw = np.empty(array.nbytes + 1, dtype=np.uint8)
        unaligned = np.ndarray(array.shape, dtype=float, buffer=raw, offset=1)
        unaligned[:] = array
        cases.append(unaligned)
        for case in cases:
            with self.subTest(strides=case.strides, dtype=case.dtype, aligned=case.flags.aligned):
                self.compare(case, route="astropy", axis=0)

    def test_masked_and_quantity_never_reinterpreted(self):
        array = np.arange(3 * 7 * 11, dtype=float).reshape(3, 7, 11)
        masked = np.ma.array(array, mask=array % 3 == 0, fill_value=-123.0)
        before_mask, before_fill = masked.mask.tobytes(), masked.fill_value
        self.compare(masked, route="astropy", axis=0)
        self.assertEqual(masked.mask.tobytes(), before_mask)
        self.assertEqual(masked.fill_value, before_fill)
        self.compare(array * u.electron, route="astropy", axis=0)

    def test_dtype_metadata_and_noncanonical_descriptor_fallback(self):
        dtype = np.dtype("f8", metadata={"meaning": "counts"})
        array = np.arange(42.0, dtype=dtype).reshape(3, 2, 7)
        result = self.compare(array, route="astropy", axis=0)
        self.assertIs(result.dtype, dtype)
        self.assertEqual(result.dtype.metadata, {"meaning": "counts"})
        with self.assertRaisesRegex(TypeError, "canonical"):
            candidate._native.short_stack_mad_axis0(array)
        dtype = np.dtype("f8").newbyteorder("=")
        self.assertIsNot(dtype, np.dtype("f8"))
        array = np.ndarray((3, 2, 7), dtype=dtype)
        array[:] = np.arange(42.0).reshape(3, 2, 7)
        self.compare(array, route="astropy", axis=0)
        with self.assertRaisesRegex(TypeError, "canonical"):
            candidate._native.short_stack_mad_axis0(array)

    def test_subclass_dispatch_and_custom_failure_stage(self):
        class Subclass(np.ndarray):
            calls = []

            def __array_function__(self, function, types, args, kwargs):
                self.calls.append((function, kwargs.copy()))
                return super().__array_function__(function, types, args, kwargs)

        array = np.arange(42.0).reshape(3, 2, 7).view(Subclass)
        Subclass.calls = []
        expected = observed(original, array, axis=0)
        calls = Subclass.calls.copy()
        Subclass.calls = []
        actual = observed(candidate.median_absolute_deviation, array, axis=0)
        self.assertEqual(actual[1:], expected[1:])
        self.assertEqual(Subclass.calls, calls)
        self.assertIs(type(actual[0]), type(expected[0]))
        self.assertEqual(actual[0].tobytes(), expected[0].tobytes())

        def run(function):
            calls = []

            def callback(value, **kwargs):
                calls.append((value.shape, value.tobytes(), kwargs.copy()))
                if len(calls) == 2:
                    warnings.warn("second median rejected", RuntimeWarning)
                    raise TypeError("callback second stage")
                return np.median(value, **kwargs)

            result = observed(function, np.asarray(array), axis=0, func=callback)
            return result, calls

        self.assertEqual(run(candidate.median_absolute_deviation), run(original))

    def test_unsupported_dtypes(self):
        for dtype in (np.float32, np.int32, np.uint64, np.complex128):
            array = np.arange(3 * 2 * 7).reshape(3, 2, 7).astype(dtype)
            self.compare(array, route="astropy", axis=0)

    def test_other_axes_and_options(self):
        array = np.arange(3 * 2 * 7, dtype=float).reshape(3, 2, 7)
        for kwargs in (
            {"axis": 1},
            {"axis": -3},
            {"axis": (0, 1)},
            {"axis": 0, "func": np.median},
            {"axis": 0, "ignore_nan": True},
            {"axis": 0, "ignore_nan": None},
        ):
            self.compare(array, route="astropy", **kwargs)

    def test_failed_axes_and_reference_failures(self):
        array = np.arange(3 * 2 * 7, dtype=float).reshape(3, 2, 7)
        for axis in (3, -4, (0, 0), "x"):
            self.compare(array, route="astropy", axis=axis)
        for frames in (0, 1, 2, 4, 7):
            self.compare(np.ones((frames, 2, 3)), route="astropy", axis=0)

    def test_custom_callback_order_and_arguments(self):
        array = np.arange(3 * 2 * 7, dtype=float).reshape(3, 2, 7)

        def run(function):
            calls = []

            def median(value, **kwargs):
                calls.append(
                    (type(value), value.shape, value.dtype, value.tobytes(), kwargs.copy())
                )
                return np.median(value, **kwargs)

            result = function(array, axis=0, func=median)
            return result, calls

        expected, calls = run(original)
        actual, actual_calls = run(candidate.median_absolute_deviation)
        self.assert_same(expected, actual)
        self.assertEqual(actual_calls, calls)
        self.assertEqual(len(calls), 2)

    def test_array_protocol_callback_once(self):
        def run(function):
            class Convert:
                calls = 0

                def __array__(self, dtype=None, copy=None):
                    self.calls += 1
                    return np.arange(42.0, dtype=dtype).reshape(3, 2, 7)

            value = Convert()
            result = function(value, axis=0)
            return result, value.calls

        expected, calls = run(original)
        actual, actual_calls = run(candidate.median_absolute_deviation)
        self.assert_same(expected, actual)
        self.assertEqual(actual_calls, calls)
        self.assertEqual(calls, 1)

    def test_error_policy_and_errcall_delegate(self):
        array = np.arange(42.0).reshape(3, 2, 7)
        for policy in ("raise", "warn", "ignore", "call", "print", "log"):
            with np.errstate(all=policy):
                self.compare(array, route="astropy", axis=0)

        def callback(*args):
            return None

        old = np.seterrcall(callback)
        try:
            self.compare(array, route="astropy", axis=0)
        finally:
            np.seterrcall(old)
        with np.errstate(all="raise"):
            self.compare(np.full((6, 2, 3), 1e308), route="astropy", axis=0)

    @pytest.mark.skipif(
        sys.platform != "linux" or platform.machine() != "x86_64",
        reason="Linux x86_64 fenv ABI test; public fallback parity still runs on other platforms",
    )
    def test_rounding_mode_falls_back_and_restores(self):
        libm = ctypes.CDLL("libm.so.6")
        old = libm.fegetround()
        try:
            for mode in (0x400, 0x800, 0xC00):
                self.assertEqual(libm.fesetround(mode), 0)
                self.assertFalse(candidate._native.short_stack_fp_supported())
                array = np.arange(42.0).reshape(3, 2, 7) / 3.0
                self.compare(array, route="astropy", axis=0)
        finally:
            self.assertEqual(libm.fesetround(old), 0)
        self.assertTrue(candidate._native.short_stack_fp_supported())

    def test_private_ffi_rejects_wrong_shapes_types_and_storage(self):
        native = candidate._native.short_stack_mad_axis0
        for invalid in (
            [],
            np.ones((3, 2)),
            np.ones((3, 2, 3), dtype=np.float32),
            np.ones((3, 2, 3), dtype=">f8"),
            np.ma.array(np.ones((3, 2, 3))),
        ):
            with self.assertRaises(TypeError):
                native(invalid)

        class Subclass(np.ndarray):
            pass

        with self.assertRaises(TypeError):
            native(np.ones((3, 2, 3)).view(Subclass))
        for frames in (0, 1, 2, 4, 7):
            with self.assertRaises(ValueError):
                native(np.ones((frames, 2, 3)))
        array = np.ones((3, 2, 3))
        with self.assertRaises(ValueError):
            native(array[:, :, ::-1])
        raw = np.empty(array.nbytes + 1, dtype=np.uint8)
        unaligned = np.ndarray(array.shape, dtype=float, buffer=raw, offset=1)
        with self.assertRaises(ValueError):
            native(unaligned)
        # Reserved virtual allocation; rejected before a snapshot/read occurs.
        too_many = np.empty((3, 2049, 2048))
        with self.assertRaisesRegex(ValueError, "pixel count"):
            native(too_many)


    def test_mad_std_and_public_backend_controls(self):
        from astropy.stats import mad_std

        for frames in (3, 6):
            data = np.random.default_rng(frames).normal(size=(frames, 17, 19))
            for axis in (0, (0,)):
                expected = mad_std(data, axis=axis)
                with capture_dispatch() as events:
                    actual = candidate.mad_std(data, axis=axis)
                self.assert_same(expected, actual)
                self.assertEqual(
                    next(iter(events))[1], "rust" if audited_native_available() else "astropy"
                )
                with use_backend("astropy"), capture_dispatch() as events:
                    actual = candidate.mad_std(data, axis=axis)
                self.assert_same(expected, actual)
                self.assertEqual(next(iter(events))[1], "astropy")
                with patch.dict("os.environ", {"RASTROPY_DISABLE_ACCELERATION": "1"}):
                    with capture_dispatch() as events:
                        actual = candidate.mad_std(data, axis=axis)
                self.assert_same(expected, actual)
                self.assertEqual(next(iter(events))[1], "astropy")

    def test_unverified_reference_version_declines(self):
        data = np.arange(42.0).reshape(3, 2, 7)
        with patch.object(candidate, "_ASTROPY_VERSION", "unverified"):
            self.compare(data, route="astropy", axis=0)
        with patch.object(np, "__version__", "unverified"):
            self.compare(data, route="astropy", axis=(0,))

    def test_native_numeric_or_fp_decline_calls_reference_once(self):
        data = np.arange(42.0).reshape(3, 2, 7)
        expected = original(data, axis=(0,))
        with patch.object(candidate._native, "short_stack_mad_axis0", return_value=None) as native:
            with patch.object(
                candidate._reference, "median_absolute_deviation", wraps=original
            ) as reference:
                with capture_dispatch() as events:
                    actual = candidate.median_absolute_deviation(data, axis=(0,))
        self.assert_same(expected, actual)
        if audited_versions():
            native.assert_called_once_with(data)
        else:
            native.assert_not_called()
        reference.assert_called_once_with(data, axis=(0,), func=None, ignore_nan=False)
        self.assertEqual(next(iter(events))[1], "astropy")


if __name__ == "__main__":
    unittest.main(verbosity=2)
