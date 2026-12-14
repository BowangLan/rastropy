"""Unexecuted focused obligations for observed3/100-array admission, both cache algorithms."""

import gc
import unittest
import warnings
import weakref
from unittest.mock import patch

import erfa
import numpy as np
from rastropy_ephemeris_test_identity import assert_ephemeris_runtime_identity
from test_ephemeris_cache import capture, dates, same

import rastropy._ephemeris as c

ORIGINAL = erfa.core.epv00
BACKENDS = ("rust", "numpy_exact_bytes")
SIZES = (3, 100)


@unittest.skipUnless(
    c._runtime_supported(), "EPV00 native obligations require its exact admitted release/runtime"
)
class SmallArrayObligations(unittest.TestCase):
    def setUp(self):
        assert_ephemeris_runtime_identity()
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertTrue(c._guards())

    def tearDown(self):
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertIs(erfa.core.epv00, ORIGINAL)
        self.assertIsNone(c._CONTEXT.get())

    def test_exact_miss_equal_copy_hit_metadata_inputs_and_original_bindings(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    a, b = dates(n)
                    a.flags.writeable = b.flags.writeable = False
                    before = (
                        a.tobytes(),
                        b.tobytes(),
                        a.shape,
                        b.shape,
                        a.strides,
                        b.strides,
                        a.flags.writeable,
                        b.flags.writeable,
                    )
                    expected = ORIGINAL(a, b)
                    core, raw = erfa.core.epv00, erfa.core.ufunc.epv00
                    with c._EphemerisReuse(backend=backend) as scope:
                        first = erfa.epv00(a, b)
                        hit = erfa.epv00(a.copy(), b.copy())
                        same(self, first, expected)
                        same(self, hit, expected)
                        self.assertIs(erfa.core.epv00, core)
                        self.assertIs(erfa.core.ufunc.epv00, raw)
                        for left, right in zip(first, hit, strict=True):
                            self.assertFalse(np.shares_memory(left, right))
                        self.assertEqual(scope.counts, {"misses": 1, "stores": 1, "hits": 1})
                        self.assertEqual(scope.cache.stats()["hits"], 1)
                    self.assertEqual(scope.cache.stats()["entries"], 0)
                    self.assertEqual(scope.cache.stats()["payload_bytes"], 0)
                    self.assertTrue(scope.restored)
                    self.assertEqual(
                        before,
                        (
                            a.tobytes(),
                            b.tobytes(),
                            a.shape,
                            b.shape,
                            a.strides,
                            b.strides,
                            a.flags.writeable,
                            b.flags.writeable,
                        ),
                    )

    def test_result_mutation_and_input_mutation_do_not_poison_stored_bytes(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    a, b = dates(n)
                    original_a, original_b = a.copy(), b.copy()
                    expected = ORIGINAL(a, b)
                    with c._EphemerisReuse(backend=backend) as scope:
                        first = erfa.epv00(a, b)
                        first[0]["p"][:] = 123
                        first[1]["v"][:] = -456
                        a[0] += 1.0
                        same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                        first_hit = erfa.epv00(original_a, original_b)
                        same(self, first_hit, expected)
                        first_hit[0]["v"][:] = 789
                        same(self, erfa.epv00(original_a, original_b), expected)
                        self.assertEqual(scope.counts, {"misses": 2, "stores": 2, "hits": 2})

    def test_signed_zero_partitions_are_distinct_keys(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    a, b = dates(n)
                    b[:] = 0.0
                    negative_zero = b.copy()
                    negative_zero[0] = -0.0
                    with c._EphemerisReuse(backend=backend) as scope:
                        same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                        same(self, erfa.epv00(a, negative_zero), ORIGINAL(a, negative_zero))
                        same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                        self.assertEqual(scope.counts, {"misses": 2, "stores": 2, "hits": 1})

    def test_hot_cache_does_not_bypass_changed_original_check_callable(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    a, b = dates(n)
                    calls = []

                    def observed_check(status, name):
                        calls.append(name)
                        return c._CHECK(status, name)

                    with c._EphemerisReuse(backend=backend) as scope:
                        erfa.epv00(a, b)
                        with patch.object(erfa.core, "check_errwarn", observed_check):
                            actual = erfa.epv00(a, b)
                        same(self, actual, ORIGINAL(a, b))
                        self.assertEqual(calls, ["epv00"])
                        self.assertEqual(scope.counts, {"misses": 1, "stores": 1})
                        self.assertEqual(scope.fallbacks, {"global_policy_or_binding": 1})

    def test_input_objects_not_retained_and_small_budget_eviction_is_bounded(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    with c._EphemerisReuse(
                        backend=backend, max_bytes=32768, max_entries=1
                    ) as scope:
                        a, b = dates(n)
                        a_ref, b_ref = weakref.ref(a), weakref.ref(b)
                        erfa.epv00(a, b)
                        del a, b
                        gc.collect()
                        self.assertIsNone(a_ref())
                        self.assertIsNone(b_ref())
                        a, b = dates(n, 1)
                        erfa.epv00(a, b)
                        stats = scope.cache.stats()
                        self.assertEqual(stats["entries"], 1)
                        self.assertEqual(stats["evictions"], 1)
                        self.assertLessEqual(stats["accounted_bytes"], stats["max_bytes"])
                    self.assertEqual(scope.cache.stats()["entries"], 0)

    def test_other_small_lengths_scalar_nd_and_broadcast_remain_original_fallbacks(self):
        cases = [dates(n) for n in (0, 1, 2, 4, 99, 101, 255)]
        a, b = dates(3)
        cases.extend(
            (
                (a[0].item(), b[0].item()),
                (a.reshape(1, 3), b.reshape(1, 3)),
                (a, b[:1]),
                (a[::-1], b),
                (a.astype("f4"), b),
            )
        )
        for backend in BACKENDS:
            for a, b in cases:
                with self.subTest(backend=backend, shape=getattr(a, "shape", None)):
                    expected, error, emitted = capture(lambda: ORIGINAL(a, b))
                    with c._EphemerisReuse(backend=backend) as scope:
                        actual, actual_error, actual_emitted = capture(lambda: erfa.epv00(a, b))
                        self.assertEqual(actual_error, error)
                        self.assertEqual(actual_emitted, emitted)
                        if error is None:
                            for x, y in zip(actual, expected, strict=True):
                                self.assertEqual(x.shape, y.shape)
                                self.assertEqual(x.dtype, y.dtype)
                                self.assertEqual(x.tobytes(), y.tobytes())
                        self.assertFalse(scope.counts)
                        self.assertEqual(scope.fallbacks, {"array_domain": 1})

    def test_date_fences_nonfinite_subnormal_and_original_warnings_errors(self):
        for backend in BACKENDS:
            for n in SIZES:
                for which, value in (
                    (0, 2415020.0),
                    (0, 2488070.0),
                    (0, 2457545.5),
                    (0, np.nan),
                    (1, np.inf),
                    (1, np.nextafter(0.0, 1.0)),
                ):
                    with self.subTest(backend=backend, rows=n, which=which, value=value):
                        a, b = dates(n)
                        (a if which == 0 else b)[0] = value
                        expected, error, emitted = capture(lambda: ORIGINAL(a, b))
                        with c._EphemerisReuse(backend=backend) as scope:
                            actual, actual_error, actual_emitted = capture(lambda: erfa.epv00(a, b))
                            self.assertEqual(actual_error, error)
                            self.assertEqual(actual_emitted, emitted)
                            if error is None:
                                for x, y in zip(actual, expected, strict=True):
                                    self.assertEqual(x.tobytes(), y.tobytes())
                            self.assertFalse(scope.counts)
                            self.assertEqual(scope.fallbacks, {"date_domain": 1})
                a, b = dates(n)
                a[:] = 2400000.0
                with warnings.catch_warnings():
                    warnings.simplefilter("error", erfa.ErfaWarning)
                    with self.assertRaises(erfa.ErfaWarning) as reference_error:
                        ORIGINAL(a, b)
                    with c._EphemerisReuse(backend=backend) as scope:
                        with self.assertRaises(erfa.ErfaWarning) as candidate_error:
                            erfa.epv00(a, b)
                        self.assertFalse(scope.counts)
                        self.assertFalse(scope.cache.stats()["entries"])
                    self.assertEqual(str(candidate_error.exception), str(reference_error.exception))

    def test_scope_body_exception_restores_owned_binding_and_clears_cache(self):
        for backend in BACKENDS:
            for n in SIZES:
                with self.subTest(backend=backend, rows=n):
                    a, b = dates(n)
                    body = RuntimeError("original body failure")
                    with self.assertRaises(RuntimeError) as caught:
                        with c._EphemerisReuse(backend=backend) as scope:
                            erfa.epv00(a, b)
                            raise body
                    self.assertIs(caught.exception, body)
                    self.assertIs(erfa.epv00, ORIGINAL)
                    self.assertFalse(scope.cache.stats()["entries"])
                    self.assertTrue(scope.restored)


if __name__ == "__main__":
    unittest.main()
