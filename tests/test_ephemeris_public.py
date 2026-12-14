"""Prospective public factory, real backend controls and module ownership gates."""

import subprocess
import sys
import unittest

import erfa
import pytest
from rastropy_ephemeris_test_identity import assert_ephemeris_runtime_identity
from test_ephemeris_cache import dates, same

import rastropy._ephemeris as c
from rastropy import reuse_ephemerides, use_backend

ORIGINAL = erfa.core.epv00


def child(code):
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def test_public_export_import_and_factory_are_lazy_and_do_not_patch():
    child("""
import sys
import erfa
original=erfa.epv00
import rastropy
assert erfa.epv00 is original
assert 'rastropy._ephemeris' not in sys.modules
assert 'reuse_ephemerides' in rastropy.__all__
from rastropy import reuse_ephemerides
assert 'rastropy._ephemeris' not in sys.modules
scope=reuse_ephemerides(max_bytes=65536,max_entries=2)
assert erfa.epv00 is original
assert not scope.active and not scope.entered and not scope.installed
assert scope.cache.stats()['entries']==0
""")


@pytest.mark.skipif(not c._runtime_supported(), reason="exact EPV00 admission runtime required")
def test_actual_public_context_real_rust_counts_layout_aliases_and_bounds():
    assert_ephemeris_runtime_identity()
    a, b = dates(100)
    a.flags.writeable = b.flags.writeable = False
    before = (a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable)
    expected = ORIGINAL(a, b)
    scope = reuse_ephemerides(max_bytes=65536, max_entries=2)
    with scope:
        assert type(scope.cache) is c.native.EphemerisCache
        assert scope.installed and erfa.epv00 is scope.wrapped
        same(unittest.TestCase(), erfa.epv00(a, b), expected)
        same(unittest.TestCase(), erfa.epv00(a.copy(), b.copy()), expected)
        assert scope.counts == {"misses": 1, "stores": 1, "hits": 1}
        assert scope.cache.stats()["hits"] == 1
        assert scope.cache.stats()["accounted_bytes"] <= 65536
    assert scope.restored and erfa.epv00 is ORIGINAL
    assert scope.cache.stats()["entries"] == scope.cache.stats()["payload_bytes"] == 0
    assert before == (a.tobytes(), b.tobytes(), a.flags.writeable, b.flags.writeable)


def test_actual_reference_backend_at_entry_never_installs_global_wrapper():
    a, b = dates(3)
    with use_backend("astropy"):
        with reuse_ephemerides() as scope:
            assert not scope.installed
            assert erfa.epv00 is ORIGINAL
            same(unittest.TestCase(), erfa.epv00(a, b), ORIGINAL(a, b))
            assert not scope.counts and not scope.fallbacks
            assert scope.cache.stats()["misses"] == scope.cache.stats()["hits"] == 0
    assert scope.restored and erfa.epv00 is ORIGINAL


@pytest.mark.parametrize("value", ["1", "true", "yes", "TRUE"])
def test_disable_environment_at_entry_is_passive_and_restores_no_foreign_binding(
    monkeypatch, value
):
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", value)
    with reuse_ephemerides() as scope:
        assert not scope.installed and erfa.epv00 is ORIGINAL

        # A passive scope did not own this temporary replacement and must not
        # overwrite it on exit. Restore the fixture explicitly afterwards.
        def replacement(*args, **kwargs):
            return ORIGINAL(*args, **kwargs)

        monkeypatch.setattr(erfa, "epv00", replacement)
    assert erfa.epv00 is replacement
    assert scope.restored and not scope.counts


@pytest.mark.skipif(not c._runtime_supported(), reason="exact EPV00 admission runtime required")
def test_hot_cache_honors_real_backend_and_disable_then_resumes(monkeypatch):
    a, b = dates(3)
    expected = ORIGINAL(a, b)
    with reuse_ephemerides() as scope:
        erfa.epv00(a, b)
        with use_backend("astropy"):
            same(unittest.TestCase(), erfa.epv00(a, b), expected)
        with monkeypatch.context() as patch:
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            same(unittest.TestCase(), erfa.epv00(a, b), expected)
        assert scope.counts == {"misses": 1, "stores": 1}
        assert scope.fallbacks == {"global_policy_or_binding": 2}
        same(unittest.TestCase(), erfa.epv00(a, b), expected)
        assert scope.counts["hits"] == 1


def test_actual_unsupported_runtime_passes_through_without_version_monkeypatches():
    if c._runtime_supported():
        # This interpreter is admitted; the public native-path tests exercise it.
        # No claim of testing an absent runtime is made.
        assert c._RUNTIME_OK
        return
    a, b = dates(3)
    with reuse_ephemerides() as scope:
        assert not scope.installed and erfa.epv00 is ORIGINAL
        same(unittest.TestCase(), erfa.epv00(a, b), ORIGINAL(a, b))
        assert not scope.counts and not scope.fallbacks
    assert scope.restored


def test_invalid_options_refused_before_global_binding_changes():
    for options in [
        {"max_bytes": True},
        {"max_bytes": 32767},
        {"max_bytes": 134217729},
        {"max_entries": False},
        {"max_entries": 0},
        {"max_entries": 33},
    ]:
        with pytest.raises(ValueError, match="bounded"):
            reuse_ephemerides(**options)
        assert erfa.epv00 is ORIGINAL
    with pytest.raises(TypeError):
        reuse_ephemerides(65536, 2)
    with pytest.raises(TypeError):
        reuse_ephemerides(backend="numpy_exact_bytes")
    assert erfa.epv00 is ORIGINAL


def test_external_main_native_pin_is_enforced_without_private_artifact_constants(monkeypatch):
    from rastropy_test_identity import assert_runtime_identity

    monkeypatch.setenv("RASTROPY_EXPECT_NATIVE_SHA", "0" * 64)
    with pytest.raises(AssertionError, match="externally trusted digest"):
        assert_runtime_identity()


def test_ownership_module_reload_rejected_without_reset_before_and_during_scope():
    child("""
import importlib
import erfa
from rastropy import reuse_ephemerides
import rastropy._ephemeris as cache
original=erfa.epv00
roots=cache._LOCAL_CODES
for inside in (False,True):
    scope=reuse_ephemerides()
    if inside:scope.__enter__()
    active=cache._ACTIVE
    try:
        try:importlib.reload(cache)
        except RuntimeError as error:assert 'cannot be reloaded' in str(error)
        else:raise AssertionError('ownership module reload accepted')
        assert cache._ACTIVE is active and cache._LOCAL_CODES is roots
        if inside:
            assert scope.active
            assert erfa.epv00 is (scope.wrapped if scope.installed else original)
    finally:
        if inside:scope.__exit__(None,None,None)
    assert erfa.epv00 is original
""")


def test_package_reload_preserves_active_registry_and_nested_scope_refusal():
    child("""
import importlib
import erfa
import rastropy
original=erfa.epv00
with rastropy.reuse_ephemerides() as scope:
    importlib.reload(rastropy)
    import rastropy._ephemeris as cache
    assert cache._ACTIVE is scope
    try:rastropy.reuse_ephemerides().__enter__()
    except cache.ScopeError:pass
    else:raise AssertionError('nested scope admitted after package reload')
assert erfa.epv00 is original and scope.restored
""")


@pytest.mark.skipif(not c._runtime_supported(), reason="exact EPV00 admission runtime required")
def test_active_namespace_eviction_falls_back_and_owner_can_still_clean_up():
    child("""
import importlib
import sys
import erfa
import numpy as np
from rastropy import reuse_ephemerides
import rastropy._ephemeris as cache
original=erfa.epv00
stale=reuse_ephemerides()
a=np.full(3,2461383.);b=np.zeros(3)
with reuse_ephemerides() as scope:
    erfa.epv00(a,b)
    assert scope.counts=={'misses':1,'stores':1}
    removed=sys.modules.pop('rastropy._ephemeris')
    assert removed is cache
    actual=erfa.epv00(a,b)
    expected=original(a,b)
    assert all(x.tobytes()==y.tobytes() for x,y in zip(actual,expected))
    assert scope.fallbacks=={'global_policy_or_binding':1}
    try:importlib.import_module('rastropy._ephemeris')
    except RuntimeError as error:assert 'canonical ERFA' in str(error)
    else:raise AssertionError('second active ownership namespace admitted')
assert erfa.epv00 is original and scope.restored
try:stale.__enter__()
except cache.ScopeError as error:assert 'stale' in str(error)
else:raise AssertionError('stale owner entered')
# Re-register only the actual removed module; no fake module is introduced.
sys.modules['rastropy._ephemeris']=removed
with reuse_ephemerides() as again:assert again.active
assert erfa.epv00 is original
""")


def test_observed_exact_release_runtime_requires_feature_admission():
    import astropy
    import numpy

    import rastropy

    observed = (
        sys.implementation.name,
        sys.version_info[:2],
        sys.platform,
        astropy.__version__,
        numpy.__version__,
        erfa.__version__,
    )
    if observed == ("cpython", (3, 12), "linux", "7.2.4", "2.5.5", "2.0.1.5"):
        if c.native.build_info()["debug_assertions"] is False:
            # A misregistered feature must fail on the actual admitted release
            # runtime, instead of silently turning every native obligation off.
            assert c.native.ephemeris_cache_info()["crate_version"] == rastropy.__version__
            assert c._runtime_supported()


@pytest.mark.skipif(not c._runtime_supported(), reason="exact EPV00 admission runtime required")
def test_removed_native_export_declines_without_losing_owner_cleanup(monkeypatch):
    a, b = dates(3)
    expected = ORIGINAL(a, b)
    with reuse_ephemerides() as scope:
        erfa.epv00(a, b)
        for name in ("EphemerisCache", "ephemeris_cache_info", "ephemeris_rounding_nearest"):
            with monkeypatch.context() as patch:
                patch.delattr(c.native, name)
                same(unittest.TestCase(), erfa.epv00(a, b), expected)
        assert scope.counts == {"misses": 1, "stores": 1}
        assert scope.fallbacks == {"global_policy_or_binding": 3}
        same(unittest.TestCase(), erfa.epv00(a, b), expected)
        assert scope.counts["hits"] == 1
    assert scope.restored and erfa.epv00 is ORIGINAL


@pytest.mark.skipif(not c._runtime_supported(), reason="exact EPV00 admission runtime required")
@pytest.mark.parametrize("phase", ["after_owner", "after_wrapper"])
def test_entry_setup_exception_rolls_back_owned_state_and_allows_fresh_scope(phase):
    # Each child has fresh ownership and trace state. These are line events
    # inside setup, not Python's external function-return trace callback.
    child(
        "PHASE = "
        + repr(phase)
        + "\n"
        + """
import inspect
import sys
import erfa
import numpy as np
from rastropy import reuse_ephemerides
import rastropy._ephemeris as cache
assert cache._runtime_supported()
original=erfa.epv00
scope=reuse_ephemerides()
code=type(scope).__enter__.__code__
lines,start=inspect.getsourcelines(type(scope).__enter__)
marker='if install:' if PHASE=='after_owner' else 'self.installed = True'
target=next(start+i for i,line in enumerate(lines) if line.strip()==marker)
class MarkerError(RuntimeError):pass
failure=MarkerError(PHASE)
observed={}
def trace(frame,event,arg):
    if frame.f_code is code and event=='line' and frame.f_lineno==target:
        observed['owner']=cache._ACTIVE is scope
        observed['context']=cache._CONTEXT.get() is scope
        observed['wrapper']=erfa.epv00 is scope.wrapped
        raise failure
    return trace
prior=sys.gettrace()
try:
    sys.settrace(trace)
    try:
        with scope:raise AssertionError('failed entry reached body')
    except MarkerError as error:assert error is failure
    else:raise AssertionError('entry did not raise original exception')
finally:sys.settrace(prior)
assert observed=={'owner':True,'context':True,'wrapper':PHASE=='after_wrapper'}
assert cache._ACTIVE is None and cache._CONTEXT.get() is None
assert not scope.active and not scope.entered and not scope.installed
assert scope.owner is None and scope.token is None
assert scope.cache.stats()['entries']==scope.cache.stats()['payload_bytes']==0
assert erfa.epv00 is original
with reuse_ephemerides() as following:
    assert following.installed and cache._ACTIVE is following
    a=np.full(3,2461383.);b=np.zeros(3)
    first=erfa.epv00(a,b);second=erfa.epv00(a,b)
    assert all(x.tobytes()==y.tobytes() for x,y in zip(first,second))
    assert following.counts=={'misses':1,'stores':1,'hits':1}
assert erfa.epv00 is original and following.restored
assert cache._ACTIVE is None and cache._CONTEXT.get() is None
"""
    )
