"""Bounded256-date policy and unchanged-byte differential checks."""

import cProfile
import json
import os
import subprocess
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import erfa
import numpy as np
from rastropy_ephemeris_test_identity import assert_ephemeris_runtime_identity

import rastropy._ephemeris as c

ROOT = Path(__file__).resolve().parent
ORIGINAL = erfa.core.epv00
MON = getattr(sys, "monitoring", None)
TOOL = 3
EVENT = MON.events.PY_START if MON is not None else None
BACKENDS = ("rust", "numpy_exact_bytes")


def dates():
    return np.full(256, 2457545.0), np.linspace(-0.49, 0.49, 256)


def bits(test, a, b):
    test.assertIs(type(a), type(b))
    for x, y in zip(a, b):
        test.assertIs(type(x), type(y))
        test.assertIs(x.dtype, y.dtype)
        test.assertEqual(x.shape, y.shape)
        test.assertEqual(x.strides, y.strides)
        test.assertEqual(x.flags, y.flags)
        test.assertEqual(x.tobytes(), y.tobytes())
        test.assertIsNone(x.base)
        for field in ("p", "v"):
            test.assertIs(x[field].base, x)
            test.assertTrue(np.shares_memory(x[field], x))
    test.assertFalse(np.shares_memory(a[0], a[1]))


def cleanup(code=None):
    if MON.get_tool(TOOL) is None:
        MON.use_tool_id(TOOL, "cleanup")
    MON.set_events(TOOL, 0)
    if code is not None:
        MON.set_local_events(TOOL, code, 0)
    MON.register_callback(TOOL, EVENT, None)
    MON.free_tool_id(TOOL)


@contextmanager
def monitored(code=None, *, global_events=False, free=False, callback=None):
    if MON.get_tool(TOOL) is not None:
        raise RuntimeError("test tool already occupied")
    MON.use_tool_id(TOOL, "private-monitoring-test")
    if callback is not None:
        MON.register_callback(TOOL, EVENT, callback)
    if code is not None:
        MON.set_local_events(TOOL, code, EVENT)
    if global_events:
        MON.set_events(TOOL, EVENT)
    if free:
        MON.free_tool_id(TOOL)
    try:
        yield
    finally:
        cleanup(code)


@unittest.skipUnless(
    c._runtime_supported(), "EPV00 native obligations require its exact admitted release/runtime"
)
class MonitoringTests(unittest.TestCase):
    def setUp(self):
        assert_ephemeris_runtime_identity()
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertTrue(c._MONITOR_CAPI_OK)
        self.assertTrue(c._HELPERS_OK)
        self.assertTrue(c._SOURCE_OK)
        self.assertTrue(c._python_runtime_quiet())

    def tearDown(self):
        self.assertIs(erfa.epv00, ORIGINAL)
        self.assertTrue(c._python_runtime_quiet())
        self.assertTrue(all(MON.get_tool(i) is None and MON.get_events(i) == 0 for i in range(6)))

    def test_normal_miss_hit_owned_outputs_input_and_binding_state(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                a, b = dates()
                state = (a.tobytes(), b.tobytes())
                expected = ORIGINAL(a, b)
                with c._EphemerisReuse(backend=backend) as scope:
                    bits(self, erfa.epv00(a, b), expected)
                    bits(self, erfa.epv00(a, b), expected)
                    self.assertEqual(scope.counts, {"misses": 1, "stores": 1, "hits": 1})
                self.assertFalse(scope.active)
                self.assertTrue(scope.restored)
                self.assertEqual(scope.cache.stats()["payload_bytes"], 0)
                self.assertEqual(state, (a.tobytes(), b.tobytes()))

    def test_cprofile_hot_cache_declines_and_calls_original_once(self):
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                a, b = dates()
                expected = ORIGINAL(a, b)
                profile = cProfile.Profile()
                inside = {}
                with c._EphemerisReuse(backend=backend) as scope:
                    erfa.epv00(a, b)

                    def call():
                        inside["profile_none"] = sys.getprofile() is None
                        inside["tool"] = MON.get_tool(2)
                        return erfa.epv00(a, b)

                    actual = profile.runcall(call)
                    bits(self, actual, expected)
                    self.assertEqual(scope.counts.get("hits", 0), 0)
                    self.assertEqual(scope.fallbacks["global_policy_or_binding"], 1)
                    self.assertEqual(scope.cache.stats()["misses"], 1)
                    self.assertEqual(
                        sum(
                            row.callcount
                            for row in profile.getstats()
                            if row.code is ORIGINAL.__code__
                        ),
                        1,
                    )
                self.assertTrue(inside["profile_none"])
                self.assertEqual(inside["tool"], "cProfile")

    def test_every_registered_inactive_slot_declines_and_native_resumes_after_free(self):
        for tool in range(6):
            for backend in BACKENDS:
                with self.subTest(tool=tool, backend=backend):
                    a, b = dates()
                    expected = ORIGINAL(a, b)
                    with c._EphemerisReuse(backend=backend) as scope:
                        erfa.epv00(a, b)
                        MON.use_tool_id(tool, "inactive-no-events")
                        try:
                            self.assertEqual(MON.get_events(tool), 0)
                            self.assertFalse(c._python_runtime_quiet())
                            bits(self, erfa.epv00(a, b), expected)
                            self.assertEqual(scope.counts.get("hits", 0), 0)
                        finally:
                            MON.free_tool_id(tool)
                        bits(self, erfa.epv00(a, b), expected)
                        self.assertEqual(scope.counts["hits"], 1)

    def test_registered_callback_without_events_still_declines(self):
        a, b = dates()
        observed = []
        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            with monitored(callback=lambda *args: observed.append(1)):
                bits(self, erfa.epv00(a, b), ORIGINAL(a, b))
                self.assertEqual(scope.counts.get("hits", 0), 0)
            self.assertEqual(observed, [])
            self.assertEqual(scope.fallbacks["global_policy_or_binding"], 1)

    def test_registered_global_and_local_callbacks_preserve_original_event_calls(self):
        for global_events in (False, True):
            for backend in BACKENDS:
                with self.subTest(global_events=global_events, backend=backend):
                    a, b = dates()
                    expected = ORIGINAL(a, b)
                    seen = []

                    def callback(code, offset):
                        if code is ORIGINAL.__code__:
                            seen.append("original")

                    with c._EphemerisReuse(backend=backend) as scope:
                        erfa.epv00(a, b)
                        with monitored(
                            None if global_events else ORIGINAL.__code__,
                            global_events=global_events,
                            callback=callback,
                        ):
                            for _ in range(2):
                                bits(self, erfa.epv00(a, b), expected)
                        self.assertEqual(seen, ["original", "original"])
                        self.assertEqual(scope.counts.get("hits", 0), 0)
                        self.assertEqual(scope.fallbacks["global_policy_or_binding"], 2)

    def test_freed_global_event_tool_still_declines(self):
        a, b = dates()
        expected = ORIGINAL(a, b)
        seen = []

        def callback(code, offset):
            if code is ORIGINAL.__code__:
                seen.append(1)

        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            with monitored(global_events=True, free=True, callback=callback):
                self.assertIsNone(MON.get_tool(TOOL))
                self.assertNotEqual(MON.get_events(TOOL), 0)
                bits(self, erfa.epv00(a, b), expected)
                self.assertEqual(scope.counts.get("hits", 0), 0)
        self.assertEqual(seen, [1])

    def test_freed_local_original_and_check_codes_decline(self):
        for target in (ORIGINAL.__code__, c._CHECK.__code__):
            for backend in BACKENDS:
                with self.subTest(code=target.co_name, backend=backend):
                    a, b = dates()
                    expected = ORIGINAL(a, b)
                    seen = []

                    def callback(code, offset):
                        if code is target:
                            seen.append(1)

                    with c._EphemerisReuse(backend=backend) as scope:
                        erfa.epv00(a, b)
                        with monitored(target, free=True, callback=callback):
                            self.assertIsNone(MON.get_tool(TOOL))
                            self.assertEqual(MON.get_events(TOOL), 0)
                            self.assertNotEqual(MON.get_local_events(TOOL, target), 0)
                            bits(self, erfa.epv00(a, b), expected)
                            self.assertEqual(scope.counts.get("hits", 0), 0)
                        self.assertEqual(seen, [1])
                        self.assertEqual(scope.fallbacks["global_policy_or_binding"], 1)

    def test_freed_local_actual_wrapper_and_helper_codes_decline(self):
        for helper_name in ("wrapped", "arrays", "guards"):
            a, b = dates()
            expected = ORIGINAL(a, b)
            with c._EphemerisReuse() as scope:
                erfa.epv00(a, b)
                target = (
                    scope.wrapped.__code__
                    if helper_name == "wrapped"
                    else (c._arrays if helper_name == "arrays" else c._guards).__code__
                )
                self.assertTrue(any(code is target for code in c._LOCAL_CODES))
                with monitored(target, free=True, callback=lambda *args: None):
                    bits(self, erfa.epv00(a, b), expected)
                    self.assertEqual(scope.counts.get("hits", 0), 0)
                self.assertEqual(scope.fallbacks["global_policy_or_binding"], 1)

    def test_local_original_callback_failure_preserves_stage_and_cleanup(self):
        class MarkerError(Exception):
            pass

        def callback(code, offset):
            if code is ORIGINAL.__code__:
                raise MarkerError("original PY_START callback")

        a, b = dates()
        with monitored(ORIGINAL.__code__, free=True, callback=callback):
            with self.assertRaisesRegex(MarkerError, "original PY_START callback"):
                ORIGINAL(a, b)
        scope = c._EphemerisReuse()
        with self.assertRaisesRegex(MarkerError, "original PY_START callback"):
            with scope:
                with monitored(ORIGINAL.__code__, free=True, callback=callback):
                    erfa.epv00(a, b)
        self.assertTrue(scope.restored)
        self.assertFalse(scope.active)
        self.assertEqual(scope.cache.stats()["payload_bytes"], 0)
        self.assertFalse(scope.counts)

    def test_live_query_alias_changes_decline_without_calling_replacements(self):
        for owner, name in (
            (sys, "getprofile"),
            (sys, "gettrace"),
            (MON, "get_tool"),
            (MON, "get_events"),
            (MON, "get_local_events"),
        ):
            with self.subTest(name=name):
                a, b = dates()
                expected = ORIGINAL(a, b)
                called = []

                def replacement(*args):
                    called.append(args)
                    return None

                with c._EphemerisReuse() as scope:
                    erfa.epv00(a, b)
                    with patch.object(owner, name, replacement):
                        bits(self, erfa.epv00(a, b), expected)
                    self.assertEqual(called, [])
                    self.assertEqual(scope.counts.get("hits", 0), 0)
                    bits(self, erfa.epv00(a, b), expected)
                    self.assertEqual(scope.counts["hits"], 1)

    def test_live_namespace_and_helper_alias_drift_decline(self):
        a, b = dates()
        expected = ORIGINAL(a, b)
        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            with patch.object(sys, "monitoring", None):
                bits(self, erfa.epv00(a, b), expected)
            with patch.object(c, "_arrays", lambda *args: True):
                bits(self, erfa.epv00(a, b), expected)
            self.assertEqual(scope.counts.get("hits", 0), 0)
            self.assertEqual(scope.fallbacks["global_policy_or_binding"], 2)

    def test_legacy_profile_trace_disable_and_array_failure_routes_unchanged(self):
        a, b = dates()
        expected = ORIGINAL(a, b)
        with c._EphemerisReuse() as scope:
            erfa.epv00(a, b)
            prior = sys.getprofile()
            try:
                sys.setprofile(lambda *args: None)
                bits(self, erfa.epv00(a, b), expected)
            finally:
                sys.setprofile(prior)
            prior = sys.gettrace()
            try:
                sys.settrace(lambda *args: None)
                bits(self, erfa.epv00(a, b), expected)
            finally:
                sys.settrace(prior)
            with patch.dict(os.environ, {"RASTROPY_DISABLE_ACCELERATION": "1"}):
                bits(self, erfa.epv00(a, b), expected)
            self.assertEqual(scope.counts.get("hits", 0), 0)
            self.assertEqual(scope.fallbacks["global_policy_or_binding"], 3)
            bits(self, erfa.epv00(a[:255], b[:255]), ORIGINAL(a[:255], b[:255]))
            self.assertEqual(scope.fallbacks["array_domain"], 1)

    def test_preimport_python_builtin_alias_and_namespace_mutations_rejected(self):
        for name in (
            "getprofile",
            "gettrace",
            "get_tool",
            "get_events",
            "get_local_events",
            "getprofile_alias",
            "gettrace_alias",
            "get_tool_alias",
            "get_events_alias",
            "get_local_events_alias",
            "namespace_fake",
            "namespace_missing",
        ):
            with self.subTest(case=name):
                child = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(ROOT / "ephemeris_preimport_monitor_probe.py"),
                        name,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    env={**os.environ, "PYTHONPATH": ""},
                )
                self.assertEqual(child.returncode, 0, child.stderr)
                result = json.loads(child.stdout)
                self.assertTrue(result["capi_admission_rejected"])
                self.assertEqual(result["untrusted_query_calls"], 0)

    def test_fixed_code_list_is_identity_unique_and_bounded_not_process_scan(self):
        self.assertEqual(len(c._LOCAL_CODES), len({id(code) for code in c._LOCAL_CODES}))
        self.assertLess(len(c._LOCAL_CODES), 100)
        self.assertTrue(any(code is ORIGINAL.__code__ for code in c._LOCAL_CODES))
        self.assertTrue(any(code is c._CHECK.__code__ for code in c._LOCAL_CODES))
        self.assertTrue(all(type(code) is types.CodeType for code in c._LOCAL_CODES))
        assert_ephemeris_runtime_identity()


if __name__ == "__main__":
    unittest.main()
