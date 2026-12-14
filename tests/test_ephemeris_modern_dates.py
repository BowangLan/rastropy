"""Prospective modern-date status, byte-output and fallback obligations."""

import unittest
import warnings

import erfa
import numpy as np
from rastropy_ephemeris_test_identity import assert_ephemeris_runtime_identity
from test_ephemeris_cache import capture, same

import rastropy._ephemeris as c

ORIGINAL = erfa.core.epv00
BACKENDS = ("rust", "numpy_exact_bytes")
LO, HI = 2415021.0, 2488069.0
CURRENT_2026 = 2461383.0  # 2026-12-08 noon, computed from stdlib calendar days.


@unittest.skipUnless(
    c._runtime_supported(), "EPV00 native obligations require its exact admitted release/runtime"
)
class ModernDateObligations(unittest.TestCase):
    def setUp(self):
        assert_ephemeris_runtime_identity()
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertTrue(c._guards())

    def tearDown(self):
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertIs(erfa.core.epv00, ORIGINAL)
        self.assertIsNone(c._CONTEXT.get())

    def assert_predicates(self, a, b, accepted):
        cache = c.native.EphemerisCache()
        eligible, payload = cache.probe(a, b)
        self.assertIs(eligible, accepted)
        self.assertIsNone(payload)
        self.assertEqual(cache.stats()["misses"], int(accepted))
        self.assertEqual(cache.stats()["rejected"], int(not accepted))
        key = c._PythonByteCache.key(a, b)
        self.assertIs(c._PythonByteCache.eligible(key), accepted)

    def test_endpoints_epoch_2026_and_normal_or_signed_zero_admission(self):
        tiny = np.finfo(np.float64).tiny
        for n in (3, 100, 256):
            for day in (LO, 2451545.0, CURRENT_2026, HI):
                for fraction in (-0.5, 0.5, -tiny, tiny, -0.0, 0.0):
                    with self.subTest(rows=n, day=day, fraction=fraction):
                        self.assert_predicates(np.full(n, day), np.full(n, fraction), True)

    def test_new_days_preserve_actual_original_outputs_and_fresh_owned_hits(self):
        # Full array bits, PV field aliasing and five flags come from the original.
        for backend in BACKENDS:
            for n in (3, 100, 256):
                for day in (LO, CURRENT_2026, HI):
                    with self.subTest(backend=backend, rows=n, day=day):
                        a = np.full(n, day)
                        b = np.resize(np.array([-0.5, -0.0, 0.0, 0.5]), n)
                        a.flags.writeable = b.flags.writeable = False
                        before = a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable
                        expected, error, emitted = capture(lambda: ORIGINAL(a, b))
                        self.assertIsNone(error)
                        self.assertEqual(emitted, [])
                        with c._EphemerisReuse(backend=backend) as scope:
                            first, first_error, first_emitted = capture(lambda: erfa.epv00(a, b))
                            hit, hit_error, hit_emitted = capture(
                                lambda: erfa.epv00(a.copy(), b.copy())
                            )
                            self.assertIsNone(first_error)
                            self.assertIsNone(hit_error)
                            self.assertEqual(first_emitted, emitted)
                            self.assertEqual(hit_emitted, emitted)
                            same(self, first, expected)
                            same(self, hit, expected)
                            for left, right in zip(first, hit, strict=True):
                                self.assertFalse(np.shares_memory(left, right))
                            self.assertEqual(scope.counts, {"misses": 1, "stores": 1, "hits": 1})
                            self.assertFalse(scope.fallbacks)
                        self.assertEqual(scope.cache.stats()["entries"], 0)
                        self.assertTrue(scope.restored)
                        self.assertEqual(
                            before, (a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable)
                        )

    def test_full_ordered_keys_and_signed_zero_are_not_normalized_in_2026(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                a = np.array([CURRENT_2026, CURRENT_2026 + 1, CURRENT_2026 + 2])
                b = np.array([0.0, -0.0, 0.25])
                changed = b.copy()
                changed[0] = -0.0
                reversed_a, reversed_b = a[::-1].copy(), b[::-1].copy()
                with c._EphemerisReuse(backend=backend) as scope:
                    for left, right in (
                        (a, b),
                        (a.copy(), b.copy()),
                        (a, changed),
                        (reversed_a, reversed_b),
                        (a, b),
                    ):
                        same(self, erfa.epv00(left, right), ORIGINAL(left, right))
                    self.assertEqual(scope.counts, {"misses": 3, "stores": 3, "hits": 2})

    def test_noninteger_nonfinite_subnormal_and_adjacent_fences_rejected(self):
        bad_left = (
            LO - 1,
            HI + 1,
            np.nextafter(LO, -np.inf),
            np.nextafter(HI, np.inf),
            LO + 0.5,
            HI - 0.5,
            np.inf,
            -np.inf,
            np.nan,
            0.0,
            -0.0,
        )
        bad_right = (
            np.nextafter(0.5, np.inf),
            np.nextafter(-0.5, -np.inf),
            np.nextafter(0.0, 1.0),
            np.nextafter(0.0, -1.0),
            np.nextafter(np.finfo(np.float64).tiny, 0.0),
            -np.nextafter(np.finfo(np.float64).tiny, 0.0),
            np.inf,
            -np.inf,
            np.nan,
        )
        for which, values in ((0, bad_left), (1, bad_right)):
            for value in values:
                with self.subTest(which=which, value=value):
                    a, b = np.full(3, CURRENT_2026), np.zeros(3)
                    (a if which == 0 else b)[0] = value
                    self.assert_predicates(a, b, False)

    def test_broader_dates_do_not_broaden_array_lengths(self):
        for n in (0, 1, 2, 4, 99, 101, 255, 131073):
            with self.subTest(rows=n):
                self.assert_predicates(np.full(n, CURRENT_2026), np.zeros(n), False)
        # No astronomical calls for the largest length fence.
        self.assert_predicates(np.full(131072, CURRENT_2026), np.zeros(131072), True)

    def test_integer_dtype_inputs_keep_original_call_fallback(self):
        for backend in BACKENDS:
            for which in (0, 1):
                with self.subTest(backend=backend, integer_input=which):
                    a, b = np.full(3, CURRENT_2026), np.zeros(3)
                    if which == 0:
                        a = a.astype(np.int64)
                    else:
                        b = b.astype(np.int64)
                    expected, error, emitted = capture(lambda: ORIGINAL(a, b))
                    with c._EphemerisReuse(backend=backend) as scope:
                        actual, actual_error, actual_emitted = capture(lambda: erfa.epv00(a, b))
                        self.assertEqual(actual_error, error)
                        self.assertEqual(actual_emitted, emitted)
                        if error is None:
                            same(self, actual, expected)
                        self.assertFalse(scope.counts)
                        self.assertEqual(scope.fallbacks, {"array_domain": 1})

    def test_outside_domain_preserves_original_warning_and_error_filter(self):
        # One full day outside either end exceeds100 Julian years with these fractions.
        for backend in BACKENDS:
            for day, fraction in ((LO - 1, -0.5), (HI + 1, 0.5)):
                with self.subTest(backend=backend, day=day):
                    a, b = np.full(3, day), np.full(3, fraction)
                    expected, error, emitted = capture(lambda: ORIGINAL(a, b))
                    self.assertIsNone(error)
                    self.assertTrue(any(item[2] is erfa.ErfaWarning for item in emitted))
                    with c._EphemerisReuse(backend=backend) as scope:
                        for _ in range(2):
                            actual, actual_error, actual_emitted = capture(lambda: erfa.epv00(a, b))
                            self.assertIsNone(actual_error)
                            self.assertEqual(actual_emitted, emitted)
                            same(self, actual, expected)
                        self.assertFalse(scope.counts)
                        self.assertEqual(scope.fallbacks, {"date_domain": 2})
                        self.assertEqual(scope.cache.stats()["entries"], 0)
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", erfa.ErfaWarning)
                        with self.assertRaises(erfa.ErfaWarning) as original_error:
                            ORIGINAL(a, b)
                        with c._EphemerisReuse(backend=backend) as scope:
                            with self.assertRaises(erfa.ErfaWarning) as actual_error:
                                erfa.epv00(a, b)
                            self.assertFalse(scope.counts)
                        self.assertEqual(str(actual_error.exception), str(original_error.exception))


if __name__ == "__main__":
    unittest.main()
