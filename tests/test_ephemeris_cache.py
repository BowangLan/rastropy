import asyncio
import ctypes
import gc
import json
import os
import sys
import threading
import unittest
import warnings
import weakref
from contextvars import copy_context
from pathlib import Path
from unittest.mock import patch

import erfa
import numpy as np
from rastropy_ephemeris_test_identity import assert_ephemeris_runtime_identity

import rastropy._ephemeris as c

ORIGINAL = erfa.core.epv00


def dates(n=256, offset=0):
    return np.full(n, 2457545.0 + offset), np.linspace(-0.49, 0.49, n)


def capture(function):
    with warnings.catch_warnings(record=True) as received:
        warnings.simplefilter("always")
        try:
            value = function()
            error = None
        except Exception as exc:
            value = None
            error = (type(exc), str(exc))
    return value, error, [(type(x.message), str(x.message), x.category) for x in received]


def same(test, left, right):
    test.assertIs(type(left), type(right))
    test.assertEqual(len(left), len(right))
    for x, y in zip(left, right):
        test.assertIs(type(x), type(y))
        test.assertIs(x.dtype, y.dtype)
        test.assertEqual(x.shape, y.shape)
        test.assertEqual(x.strides, y.strides)
        test.assertEqual(x.flags, y.flags)
        test.assertIsNone(x.base)
        test.assertTrue(x.flags.owndata)
        test.assertEqual(x.tobytes(), y.tobytes())
        for field in ("p", "v"):
            test.assertEqual(x[field].tobytes(), y[field].tobytes())
            test.assertTrue(np.shares_memory(x[field], x))
            test.assertIs(x[field].base, x)
    test.assertFalse(np.shares_memory(left[0], left[1]))


@unittest.skipUnless(
    c._runtime_supported(), "EPV00 native obligations require its exact admitted release/runtime"
)
class CacheTests(unittest.TestCase):
    def setUp(self):
        assert_ephemeris_runtime_identity()
        self.assertIs(erfa.epv00, ORIGINAL)

    def tearDown(self):
        self.assertIs(erfa.epv00, ORIGINAL)

    def test_actual_main_release_origin_and_source(self):
        assert_ephemeris_runtime_identity()
        self.assertTrue(c._SOURCE_OK)
        self.assertTrue(c._DTYPE_OK)
        self.assertTrue(c._runtime_supported())

    def test_miss_hit_fresh_output_and_field_aliases(self):
        a, b = dates()
        expected = ORIGINAL(a, b)
        with c._EphemerisReuse() as scope:
            first = erfa.epv00(a, b)
            hit = erfa.epv00(a.copy(), b.copy())
            again = erfa.epv00(a, b)
            same(self, expected, first)
            same(self, expected, hit)
            same(self, expected, again)
            self.assertIsNot(hit, again)
            for x, y in zip(hit, again):
                self.assertIsNot(x, y)
                self.assertFalse(np.shares_memory(x, y))
            self.assertEqual(scope.counts, {"misses": 1, "stores": 1, "hits": 2})
            self.assertEqual(scope.cache.stats()["hits"], 2)
        self.assertEqual(scope.cache.stats()["entries"], 0)
        self.assertEqual(scope.cache.stats()["payload_bytes"], 0)

    def test_prior_input_and_result_mutations_cannot_poison(self):
        a, b = dates()
        aa = a.copy()
        bb = b.copy()
        expected = ORIGINAL(a, b)
        with c._EphemerisReuse() as scope:
            first = erfa.epv00(a, b)
            first[0]["p"][:] = 123
            first[1]["v"][:] = -99
            a[0] += 1.0
            mutated = erfa.epv00(a, b)
            same(self, mutated, ORIGINAL(a, b))
            hit = erfa.epv00(aa, bb)
            same(self, hit, expected)
            hit[0]["p"][0, 0] = -6
            same(self, erfa.epv00(aa, bb), expected)
            self.assertEqual(scope.counts["hits"], 2)

    def test_owned_snapshots_do_not_keep_numpy_inputs(self):
        with c._EphemerisReuse() as scope:
            a, b = dates()
            wa, wb = weakref.ref(a), weakref.ref(b)
            erfa.epv00(a, b)
            del a, b
            gc.collect()
            self.assertIsNone(wa())
            self.assertIsNone(wb())
            self.assertEqual(scope.cache.stats()["entries"], 1)

    def test_randomized_exact_bits_and_state(self):
        rng = np.random.default_rng(20261207)
        for n in (256, 257, 511, 512, 1024, 4320):
            for _ in range(3):
                with self.subTest(n=n):
                    a = rng.integers(2457024, 2458120, n).astype("f8")
                    b = rng.uniform(-0.5, 0.5, n)
                    state = (a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable)
                    expected = ORIGINAL(a, b)
                    with c._EphemerisReuse() as scope:
                        same(self, erfa.epv00(a, b), expected)
                        same(self, erfa.epv00(a, b), expected)
                        self.assertEqual(scope.counts["hits"], 1)
                    self.assertEqual(
                        state, (a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable)
                    )

    def test_date_fences_and_signed_zero(self):
        for day in (2457024.0, 2458119.0):
            a, b = dates()
            a[:] = day
            b[::2] = -0.5
            b[1::2] = 0.5
            with c._EphemerisReuse() as scope:
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                self.assertEqual(scope.counts["hits"], 1)
        a, b = dates()
        b[:] = 0.0
        minus = b.copy()
        minus[0] = -0.0
        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            erfa.epv00(a, minus)
            erfa.epv00(a, b)
            self.assertEqual(scope.counts["misses"], 2)
            self.assertEqual(scope.counts["hits"], 1)

    def test_readonly_input_accepted(self):
        a, b = dates()
        a.flags.writeable = b.flags.writeable = False
        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            self.assertEqual(scope.counts["hits"], 1)

    def fallback_case(self, a, b):
        expected, e, w = capture(lambda: ORIGINAL(a, b))
        before = (getattr(a, "shape", None), getattr(b, "shape", None))
        with c._EphemerisReuse() as scope:
            result, ee, ww = capture(lambda: erfa.epv00(a, b))
            self.assertEqual(ee, e)
            self.assertEqual(ww, w)
            if e is None:
                self.assertIs(type(result), type(expected))
                for x, y in zip(result, expected):
                    self.assertIs(type(x), type(y))
                    self.assertEqual(x.dtype, y.dtype)
                    self.assertEqual(x.shape, y.shape)
                    self.assertEqual(x.tobytes(), y.tobytes())
            self.assertFalse(scope.counts)
            self.assertTrue(scope.fallbacks)
        self.assertEqual(before, (getattr(a, "shape", None), getattr(b, "shape", None)))

    def test_layout_size_dtype_and_broadcast_fallbacks(self):
        a, b = dates()
        raw = np.empty(a.nbytes + 1, dtype="u1")
        unaligned = np.ndarray(a.shape, dtype="f8", buffer=raw, offset=1)
        unaligned[:] = a
        for x, y in [
            (a[:255], b[:255]),
            (a[0], b[0]),
            (a.reshape(16, 16), b.reshape(16, 16)),
            (a[::-1], b),
            (a[::2], b[::2]),
            (a.astype(">f8"), b),
            (a.astype("f4"), b),
            (unaligned, b),
            (a.reshape(256, 1), b[:3]),
        ]:
            with self.subTest(shape=getattr(x, "shape", None), dtype=getattr(x, "dtype", None)):
                self.fallback_case(x, y)

    def test_invalid_dates_nonfinite_and_subnormal_fallbacks(self):
        for value in (2415020.0, 2488070.0, 2457545.5, np.inf, np.nan):
            a, b = dates()
            a[0] = value
            with self.subTest(jd1=value):
                self.fallback_case(a, b)
        for value in (np.nextafter(0.5, np.inf), np.nextafter(0.0, 1.0), np.nan, np.inf):
            a, b = dates()
            b[0] = value
            with self.subTest(jd2=value):
                self.fallback_case(a, b)

    def test_array_subclass_and_callbacks_not_bypassed(self):
        class Sub(np.ndarray):
            pass

        a, b = dates()
        self.fallback_case(a.view(Sub), b)

        class Array:
            def __init__(self, value):
                self.value = value
                self.calls = 0

            def __array__(self, dtype=None, copy=None):
                self.calls += 1
                return np.array(self.value, dtype=dtype, copy=True)

        value = Array(a)
        capture(lambda: ORIGINAL(value, b))
        count = value.calls
        value.calls = 0
        with c._EphemerisReuse() as scope:
            erfa.epv00(value, b)
            self.assertEqual(value.calls, count)
            self.assertEqual(scope.fallbacks["array_domain"], 1)

    def test_keyword_errors_and_original_warning_multiplicity(self):
        a, b = dates()
        for function in (
            lambda: erfa.epv00(a, date2=b),
            lambda: erfa.epv00(a, b, date1=a),
            lambda: erfa.epv00(a),
            lambda: erfa.epv00(a, b, invalid=True),
        ):
            expected, e, w = capture(function)
            with c._EphemerisReuse() as scope:
                actual, ee, ww = capture(function)
                self.assertEqual(e, ee)
                self.assertEqual(w, ww)
                self.assertFalse(scope.counts)
                if e is None:
                    same(self, actual, expected)
        a[:] = 2400000.0
        expected, e, w = capture(lambda: ORIGINAL(a, b))
        self.assertTrue(w)
        with c._EphemerisReuse() as scope:
            for _ in range(2):
                actual, ee, ww = capture(lambda: erfa.epv00(a, b))
                self.assertEqual(ww, w)
            self.assertEqual(scope.cache.stats()["entries"], 0)

    def test_error_policies_disable_and_trace_fallback(self):
        a, b = dates()
        with c._EphemerisReuse() as scope:
            with np.errstate(invalid="raise"):
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            with patch.dict(os.environ, {"RASTROPY_DISABLE_ACCELERATION": "1"}):
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            original = np.geterrcall()
            try:
                np.seterrcall(lambda *args: None)
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            finally:
                np.seterrcall(original)
            prior = sys.getprofile()
            try:
                sys.setprofile(lambda *args: None)
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            finally:
                sys.setprofile(prior)
            self.assertFalse(scope.counts)
            self.assertEqual(scope.fallbacks["global_policy_or_binding"], 4)

    def test_actual_backend_context_disables_reuse(self):
        from rastropy import use_backend

        a, b = dates()
        with use_backend("astropy"):
            with c._EphemerisReuse() as scope:
                self.assertIs(erfa.epv00, ORIGINAL)
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                self.assertFalse(scope.counts)
                self.assertFalse(scope.installed)

    def test_global_callbacks_preserve_original_calls(self):
        a, b = dates()
        calls = []

        def check(status, name):
            calls.append(name)
            return c._CHECK(status, name)

        with patch.object(erfa.core, "check_errwarn", check):
            with c._EphemerisReuse() as scope:
                erfa.epv00(a, b)
                erfa.epv00(a, b)
                self.assertFalse(scope.counts)
        self.assertEqual(calls, ["epv00", "epv00"])

    def test_live_pv_names_drift_falls_back_with_hot_cache(self):
        a, b = dates()
        names = c._DT.names
        try:
            with c._EphemerisReuse() as scope:
                erfa.epv00(a, b)
                c._DT.names = ("position", "velocity")
                expected = ORIGINAL(a, b)
                actual = erfa.epv00(a, b)
                for x, y in zip(actual, expected):
                    self.assertIs(x.dtype, y.dtype)
                    self.assertEqual(x.tobytes(), y.tobytes())
                self.assertEqual(scope.counts["hits"], 0)
                self.assertEqual(scope.fallbacks["global_policy_or_binding"], 1)
                c._DT.names = names
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                self.assertEqual(scope.counts["hits"], 1)
        finally:
            c._DT.names = names

    def test_preimport_python_helper_replacements_delegate(self):
        import subprocess

        for name in ("array", "frombuffer", "any", "raw"):
            with self.subTest(name=name):
                child = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).parent / "ephemeris_preimport_numpy_probe.py"),
                        name,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(child.returncode, 0, child.stderr)
                self.assertTrue(json.loads(child.stdout)["admission_rejected"])

    def test_hot_entry_does_not_hide_callback_failure(self):
        a, b = dates()
        error = RuntimeError("callback original error")

        def failed(status, name):
            raise error

        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            with patch.object(erfa.core, "check_errwarn", failed):
                for _ in range(2):
                    with self.assertRaises(RuntimeError) as caught:
                        erfa.epv00(a, b)
                    self.assertIs(caught.exception, error)
            self.assertEqual(scope.counts["hits"], 0)
            same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            self.assertEqual(scope.counts["hits"], 1)

    def test_rounding_policy_falls_back(self):
        lib = ctypes.CDLL("libm.so.6")
        lib.fegetround.restype = ctypes.c_int
        original = lib.fegetround()
        a, b = dates()
        try:
            self.assertEqual(lib.fesetround(0x400), 0)
            with c._EphemerisReuse() as scope:
                same(self, erfa.epv00(a, b), ORIGINAL(a, b))
                self.assertFalse(scope.counts)
        finally:
            lib.fesetround(original)

    def test_lru_memory_bound_and_clear(self):
        a, b = dates()
        with c._EphemerisReuse(max_bytes=60000, max_entries=2) as scope:
            for offset in (0, 1, 0, 2, 0, 1):
                erfa.epv00(a + offset, b)
                stats = scope.cache.stats()
                self.assertLessEqual(stats["accounted_bytes"], 60000)
                self.assertLessEqual(stats["entries"], 2)
            self.assertEqual(scope.counts["hits"], 2)
            self.assertEqual(scope.counts["misses"], 4)
            self.assertEqual(scope.cache.stats()["evictions"], 2)
        self.assertEqual(scope.cache.stats()["entries"], 0)

    def test_context_thread_nesting_and_late_calls(self):
        a, b = dates()
        with c._EphemerisReuse() as scope:
            late = erfa.epv00
            erfa.epv00(a, b)
            with self.assertRaises(c.ScopeError):
                c._EphemerisReuse().__enter__()
            errors = []

            def foreign_exit():
                try:
                    scope.__exit__(None, None, None)
                except c.ScopeError:
                    errors.append("rejected")

            thread = threading.Thread(target=foreign_exit)
            thread.start()
            thread.join()
            self.assertEqual(errors, ["rejected"])
            self.assertTrue(scope.active)
            with self.assertRaises(c.ScopeError):
                copy_context().run(scope.__exit__, None, None, None)
            self.assertTrue(scope.active)
            erfa.epv00(a, b)
            self.assertEqual(scope.counts["hits"], 1)
            outputs = []
            thread = threading.Thread(target=lambda: outputs.append(erfa.epv00(a, b)))
            thread.start()
            thread.join()
            same(self, outputs[0], ORIGINAL(a, b))
            self.assertEqual(scope.counts["hits"], 1)
        prior = dict(scope.counts)
        same(self, late(a, b), ORIGINAL(a, b))
        self.assertEqual(dict(scope.counts), prior)
        with self.assertRaises(c.ScopeError):
            scope.__exit__(None, None, None)
        with c._EphemerisReuse():
            pass

    def test_body_error_and_binding_drift_restore(self):
        error = ValueError("body")
        scope = c._EphemerisReuse()
        with self.assertRaises(ValueError) as caught:
            with scope:
                erfa.epv00 = object()
                raise error
        self.assertIs(caught.exception, error)
        self.assertTrue(scope.restored)
        self.assertTrue(scope.issues)
        with self.assertRaises(c.ScopeError):
            with c._EphemerisReuse():
                erfa.epv00 = object()

    def test_async_context_ownership(self):
        a, b = dates()

        async def main():
            release = asyncio.Event()

            async def outside():
                await release.wait()
                return erfa.epv00(a, b)

            old = asyncio.create_task(outside())
            with c._EphemerisReuse() as scope:
                erfa.epv00(a, b)
                release.set()
                same(self, await old, ORIGINAL(a, b))
                self.assertEqual(scope.counts["hits"], 0)

                async def inside():
                    return erfa.epv00(a, b)

                same(self, await asyncio.create_task(inside()), ORIGINAL(a, b))
                self.assertEqual(scope.counts["hits"], 1)

        asyncio.run(main())

    def test_private_buffer_guards_and_size(self):
        a, b = dates()
        native = c.native.EphemerisCache()
        raw = np.empty(a.nbytes + 1, "u1")
        bad = np.ndarray(a.shape, "f8", buffer=raw, offset=1)
        bad[:] = a
        with self.assertRaises(ValueError):
            native.probe(bad, b)
        with self.assertRaises((ValueError, TypeError)):
            native.probe(a.astype(">f8"), b)
        self.assertEqual(native.probe(a[:255], b[:255]), (False, None))
        with self.assertRaises(ValueError):
            native.store(a, b, np.zeros(1, "u1"), np.zeros(1, "u1"))
        large = np.full(131072, 2457545.0)
        second = np.zeros(131072)
        self.assertEqual(native.probe(large, second), (True, None))
        self.assertEqual(native.probe(np.empty(131073), np.empty(131073)), (False, None))
        for budget, entries in [(1, 1), (10**9, 1), (32768, 0), (32768, 33)]:
            with self.assertRaises(ValueError):
                c.native.EphemerisCache(budget, entries)

    def test_original_astropy_classes_and_public_values(self):
        import astropy.units as u
        from astropy.coordinates import (
            CartesianRepresentation,
            SkyCoord,
            get_body_barycentric,
            get_sun,
        )
        from astropy.time import Time

        classes = (Time, SkyCoord, CartesianRepresentation)
        t1 = Time(np.linspace(2457545.0, 2457545.3, 256), format="jd", scale="tdb")
        t2 = Time(t1, copy=True)
        before = [t.jd1.tobytes() + t.jd2.tobytes() for t in (t1, t2)]
        refsun = get_sun(t1)
        refearth = get_body_barycentric("earth", t1)
        with c._EphemerisReuse() as scope:
            sun = get_sun(t2)
            earth = get_body_barycentric("earth", t2)
            again = get_sun(t2)
            self.assertIs(type(sun), type(refsun))
            self.assertIs(type(earth), type(refearth))
            self.assertEqual(
                sun.cartesian.xyz.to_value(u.au).tobytes(),
                refsun.cartesian.xyz.to_value(u.au).tobytes(),
            )
            self.assertEqual(
                earth.xyz.to_value(u.au).tobytes(), refearth.xyz.to_value(u.au).tobytes()
            )
            self.assertEqual(
                again.cartesian.xyz.to_value(u.au).tobytes(),
                refsun.cartesian.xyz.to_value(u.au).tobytes(),
            )
            self.assertGreaterEqual(scope.counts["hits"], 1)
        self.assertEqual(before, [t.jd1.tobytes() + t.jd2.tobytes() for t in (t1, t2)])
        self.assertEqual(classes, (Time, SkyCoord, CartesianRepresentation))
        self.assertEqual(set(vars(t1)), set(vars(t2)))


_SCOPE_CLASS = c._EphemerisReuse


@unittest.skipUnless(
    c._runtime_supported(), "EPV00 native obligations require its exact admitted release/runtime"
)
class NumpyControlTests(CacheTests):
    def setUp(self):
        super().setUp()
        self.scope_patch = patch.object(
            c,
            "_EphemerisReuse",
            lambda **kwargs: _SCOPE_CLASS(backend="numpy_exact_bytes", **kwargs),
        )
        self.scope_patch.start()

    def tearDown(self):
        self.scope_patch.stop()
        super().tearDown()

    def test_independent_control_storage_and_domain(self):
        a, b = dates()
        with c._EphemerisReuse() as scope:
            self.assertIs(type(scope.cache), c._PythonByteCache)
            same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            same(self, erfa.epv00(a, b), ORIGINAL(a, b))
            self.assertEqual(scope.snapshot()["backend"], "numpy_exact_bytes")
            self.assertEqual(scope.counts["hits"], 1)
        for value in (2415020.0, 2457545.5, 2488070.0):
            a, b = dates()
            a[0] = value
            self.assertFalse(c._PythonByteCache.eligible(c._PythonByteCache.key(a, b)))
        a, b = dates()
        b[0] = np.nextafter(0.0, 1.0)
        self.assertFalse(c._PythonByteCache.eligible(c._PythonByteCache.key(a, b)))


if __name__ == "__main__":
    unittest.main()
