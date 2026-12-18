"""Differential and boundary checks for the optional Gammapy block scope."""

import json
import os
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import rastropy as rt
from rastropy import _native

pytest.importorskip("gammapy")
from gammapy.modeling import Covariance, Parameter, Parameters  # noqa: E402

from rastropy import _gammapy_covariance as g  # noqa: E402

GET = ("gammapy.Covariance.get_subcovariance", "rust", "")
PUT = ("gammapy.Covariance.set_subcovariance", "rust", "")


def test_script_directory_is_visible_before_covariance_check(tmp_path):
    folder = tmp_path / "nested"
    folder.mkdir()
    script = folder / "fit.py"
    script.write_text(
        """from gammapy.modeling import Covariance, Parameter, Parameters
p = Parameters([Parameter("index", 1.0)])
c = Covariance(p, [[4.0]])
block = c.get_subcovariance(p)
block.data[0, 0] = 9.0
c.set_subcovariance(block)
print(c.data[0, 0])
"""
    )
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "rastropy",
        "--scope",
        "gammapy-sensitivity",
        "--scope",
        "gammapy-covariance",
        "--audit",
        "nested/fit.py",
    ]
    env = dict(os.environ, PYTHONPATH=str(Path(rt.__file__).resolve().parents[1]))
    env.pop("PYTHONSAFEPATH", None)
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)

    def run():
        result = subprocess.run(
            cmd, cwd=tmp_path, env=env, capture_output=True, check=True, text=True, timeout=120
        )
        assert result.stdout.strip() == "9.0"
        return json.loads(result.stderr)["rastropy_dispatch"]

    assert run() == [
        dict(operation=key[0], backend="rust", calls=1, reason="") for key in (GET, PUT)
    ]
    (folder / "ray.py").write_text("def is_initialized():\n    return False\n")
    assert run() == []


def state(a):
    if a is None:
        return None
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base), a.tobytes()


def params(n):
    return Parameters([Parameter(f"p{i}", 1.0, error=i + 0.25) for i in range(n)])


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("n,k", [(1, 1), (4, 1), (5, 3), (11, 11), (32, 4), (45, 24)])
def test_permuted_blocks_refresh_and_reset(seed, n, k):
    pars = params(n)
    rng = np.random.default_rng(seed)
    order = rng.choice(n, k, replace=False)
    group = Parameters([pars[int(i)] for i in order])
    data = rng.uniform(-1.5, 2.5, (n, n))
    before = state(data)
    ref, other = (Covariance(pars, data.copy()) for _ in range(2))
    alias = other.data
    with rt.capture_dispatch() as calls, rt.accelerate_gammapy_covariance():
        for step in range(3):
            a = g._GET(ref, group)
            b = other.get_subcovariance(group)
            assert b.parameters is a.parameters is group
            assert type(a) is type(b) is Covariance
            assert state(b.data) == state(a.data)
            assert b.data.base is None and not np.shares_memory(b.data, other.data)
            for value in (a.data, b.data):
                if step == 0:
                    value.flat[0] = np.nextafter(value.flat[0], 0.0)
                if step == 1:
                    value.flat[-1] += 5
                if step == 2:
                    value.fill(-0.0)
                value.flags.writeable = False
            child = state(b.data)
            assert g._SET(ref, a) is other.set_subcovariance(b) is None
            assert state(alias) == state(ref.data)
            assert state(b.data) == child and alias is other.data
            if step == 0:
                unselected = np.setdiff1d(np.arange(n), order)
                assert np.array_equal(other.data[unselected], data[unselected])
    assert before == state(data)
    assert calls == {GET: 3, PUT: 3}


@pytest.mark.parametrize("reference", [0.0, -0.0, 2**-300, 0.003, 1.0, -1.0, 2.0**100, -(2.0**300)])
@pytest.mark.parametrize("direction", [-1.0, 1.0])
def test_allclose_neighbors(reference, direction):
    limit = reference + direction * (1e-8 + abs(reference) * 1e-5)
    p = params(3)
    child = Covariance(Parameters([p[1]]), [[reference]])
    for old in (np.nextafter(limit, -np.inf), limit, np.nextafter(limit, np.inf)):
        values = np.arange(9, dtype=float).reshape(3, 3)
        values[1, 1] = old
        ref = Covariance(p, values.copy())
        g._SET(ref, child)
        target = Covariance(p, values.copy())
        with rt.accelerate_gammapy_covariance(), rt.capture_dispatch() as log:
            target.set_subcovariance(child)
        assert log == {PUT: 1}
        assert state(ref.data) == state(target.data)


def test_linked_parent_and_lazy_initialization():
    p = params(4)
    pars = Parameters([p[1], p[3], p[1], p[2]])
    group = Parameters([p[2], p[1]])
    parent = Covariance(pars)
    child = Covariance(group)
    assert parent._data is child._data is None
    with rt.accelerate_gammapy_covariance(), rt.capture_dispatch() as calls:
        before = parent.get_subcovariance(group)
        assert child._data is None
        before.data[1, 1] = 5
        parent.set_subcovariance(before)
        assert parent.data[0, 0] == 5
        assert parent.data[2, 2] == p[1].error ** 2
        parent.set_subcovariance(child)
        assert child._data is not None
        assert parent.data[0, 0] == p[1].error ** 2
    assert calls == {GET: 1, PUT: 2}


def observe(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as exc:
            value = (type(exc), str(exc))
    return value, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize(
    "reason",
    [
        "negative_stride",
        "readonly",
        "duplicate",
        "singular",
        "missing",
        "masked",
        "bad_shape",
        "empty",
        "float32",
        "metadata",
        "changed_policy",
        "overlap",
        "nonfinite",
        "underflow",
        "overflow",
        "unexpected",
        "null",
        "larger",
        "child_class",
        "signaling",
        "unrelated",
    ],
)
def test_delegation_state_and_errors(reason):
    class Derived(Covariance):
        pass

    p = params(5)
    q = params(4)
    larger = params(6)

    def run(scope):
        parent = Covariance(p, np.arange(25, dtype=float).reshape(5, 5) + 1)
        child = Covariance(Parameters([p[1], p[2]]), np.eye(2))
        if reason == "negative_stride":
            parent.data = parent.data[::-1]
        if reason == "readonly":
            parent.data.flags.writeable = False
        if reason == "duplicate":
            child.parameters = Parameters([p[0], p[0]])
        if reason == "singular":
            child._data = np.array(1.0)
        if reason == "missing":
            child.parameters = Parameters([p[0], q[0]])
        if reason == "masked":
            child.data = np.ma.array(child.data, mask=[[0, 1], [1, 0]])
        if reason == "bad_shape":
            child._data = np.eye(3)
        if reason == "empty":
            child = Covariance(Parameters([]))
        if reason == "float32":
            parent.data = parent.data.astype("f4")
        if reason == "metadata":
            child.data = child.data.view(np.dtype("f8", metadata={"cov": 1}))
        if reason == "overlap":
            child.data = parent.data.ravel()[6:10].reshape(2, 2)
        if reason == "nonfinite":
            child.data.flat[-1] = np.inf
        if reason == "signaling":
            child.data.view("u8").flat[-1] = 0x7FF0000000000001
        if reason == "underflow":
            parent.data[1, 2] = np.nextafter(0.0, 1.0)
        if reason == "overflow":
            child.data[0, 0] = np.finfo("f8").max
            parent.data[1, 1] = -np.finfo("f8").max
        if reason == "null":
            child = None
        if reason == "larger":
            child = Covariance(larger)
        if reason == "unrelated":
            parent = Covariance(p)
            child = Covariance(q)
        if reason == "child_class":
            child = Derived(child.parameters, child.data)
        option = {"fail": True} if reason == "unexpected" else {}
        alias = parent._data
        with np.errstate(invalid="raise" if reason == "changed_policy" else "warn"), scope:
            result = observe(lambda: parent.set_subcovariance(child, **option))
        return (
            result,
            state(parent._data),
            alias is parent._data,
            state(child._data) if child is not None else None,
        )

    expected = run(nullcontext())
    with rt.capture_dispatch() as log:
        assert run(rt.accelerate_gammapy_covariance()) == expected
    assert not log


def test_non_parameter_selector_replays_the_public_failure():
    p = params(2)
    m = Covariance(p)
    invalid = Parameters([np.int64(1)])
    expected = observe(lambda: m.get_subcovariance(invalid))
    with rt.accelerate_gammapy_covariance(), rt.capture_dispatch() as log:
        actual = observe(lambda: m.get_subcovariance(invalid))
    assert expected == actual and expected[0][0] is TypeError
    assert not log and m._data is None


def test_ray_appearing_mid_scope_preserves_reference_copy(monkeypatch):
    p = params(2)
    a = Covariance(p, np.eye(2))
    b = Covariance(Parameters([p[0]]), [[4.0]])
    original = a.data
    with rt.accelerate_gammapy_covariance(), rt.capture_dispatch() as log:
        monkeypatch.setitem(sys.modules, "ray", SimpleNamespace(is_initialized=lambda: True))
        a.set_subcovariance(b)
    assert not log and a.data is not original
    assert a.data[0, 0] == 4 and original[0, 0] == 1


def test_scope_recovers_from_conflicts_and_exceptions(monkeypatch):
    p = params(3)
    a = Covariance(p)
    before = Covariance.get_subcovariance, Covariance.set_subcovariance
    with pytest.raises(RuntimeError, match="terminate"), rt.capture_dispatch() as log:
        with rt.accelerate_gammapy_covariance(), rt.accelerate_gammapy_covariance():
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(a.get_subcovariance, p).result().shape == (3, 3)
            with rt.use_backend("astropy"):
                a.get_subcovariance(p)
            assert not log
            a.get_subcovariance(p)
            assert log == {GET: 1}
            raise RuntimeError("terminate")
    assert before == (Covariance.get_subcovariance, Covariance.set_subcovariance)
    with monkeypatch.context() as patch:
        patch.setattr(Covariance, "get_subcovariance", before[0])
        with rt.accelerate_gammapy_covariance():
            Covariance.get_subcovariance = sentinel = object()
        assert Covariance.get_subcovariance is sentinel
    assert before == (Covariance.get_subcovariance, Covariance.set_subcovariance)


def test_direct_buffer_limits_and_atomic_rejection():
    a = np.eye(1024)
    b = np.array([[4.0]])
    assert _native.covariance_update(a, b, [1023])
    assert a[-1, -1] == 4
    for bad in ([0, 0], [], [1024]):
        assert _native.covariance_extract(a, bad) is None
        assert not _native.covariance_update(a, b, bad)
    assert not _native.covariance_update(a, a[:1, :1], [0])
    assert _native.covariance_extract(np.zeros((1025, 1025)), [1]) is None
    assert _native.covariance_extract(np.zeros((3, 4)), [1]) is None
    a.flags.writeable = False
    assert not _native.covariance_update(a, b, [1])
    assert np.array_equal(_native.covariance_extract(a, [1023]), b)
