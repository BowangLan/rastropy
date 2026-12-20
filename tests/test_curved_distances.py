"""Exact and delegated LambdaCDM redshift quadrature and scope behavior."""

import inspect
import json
import os
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM, LambdaCDM, Planck18
from astropy.cosmology import units as cu
from astropy.table import Column, MaskedColumn, Table
from scipy.integrate import quad

import rastropy as rt
from rastropy import _curved_distances as hook

ACTIVE = hook._SUPPORTED and rt._native.short_stack_fp_supported()
NATIVE = pytest.mark.skipif(not ACTIVE, reason="requires the qualified curved quadrature build")
KEYS = ("comoving_distance", "lookback_time", "absorption_distance")
SCOPE = rt.accelerate_curved_distances


def model(*, open_=True, radiation=True):
    return LambdaCDM(
        70.0,
        0.3,
        0.65 if open_ else 0.75,
        Tcmb0=2.7255 if radiation else 0.0,
        name="catalog",
        meta={"reference": ["sample"]},
    )


def snapshot(value):
    if not isinstance(value, np.ndarray):
        return type(value), repr(value)
    view = value
    chain = []
    while isinstance(view, np.ndarray):
        chain.append(
            (
                type(view),
                view.dtype.str,
                view.strides,
                view.shape,
                view.flags.num,
                tuple(getattr(view, "__dict__", {})),
                str(getattr(view, "unit", None)),
            )
        )
        view = view.base
    if view is not None:
        chain.append((type(view), bytes(view)))
    return chain, np.asarray(value).tobytes()


def state(obj):
    return (
        str(obj),
        tuple(vars(obj)),
        repr(obj.meta),
        [(k, snapshot(v)) for k, v in vars(obj).items() if isinstance(v, np.ndarray)],
        repr(obj._inv_efunc_scalar_args),
    )


def observe(fn):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            result = snapshot(fn())
        except Exception as exc:
            result = type(exc), str(exc)
    return result, [(w.category, str(w.message)) for w in notes]


def compare(key, *args, make=model, expected=False, **kwargs):
    before = [snapshot(x) for x in args]
    records = []
    for scope in (nullcontext, SCOPE):
        obj = make()
        pre = state(obj)
        with rt.capture_dispatch() as events, scope():
            result = observe(lambda: getattr(obj, key)(*args, **kwargs))
        records.append((pre, result, state(obj)))
        assert before == [snapshot(x) for x in args]
        if scope is nullcontext:
            assert not events
    assert records[0] == records[1]
    native = {k: v for k, v in events.items() if k[1] == "rust"}
    if expected and ACTIVE:
        assert native == {(f"cosmology.LambdaCDM.{expected}", "rust", "ordered quadrature"): 1}
    else:
        assert not native
    return records[0][1]


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("size", [1, 31, 32, 33, 1025, 2053, 65539])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_public_values_ownership_and_cutoffs(key, size, dtype):
    z = np.resize(
        np.array([-0.0, 0.0, 0.01, 0.1, 1.0, 2.21, 3.1, 3.3, 5.9, 6.0], dtype=dtype), size
    )
    if size % 2:
        z.flags.writeable = False
    (_, data), notes = compare(key, z, expected=key if size >= 32 else False)
    assert not notes and len(data) == 8 * size


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize(
    "open_,radiation", [(True, False), (False, False), (True, True), (False, True)]
)
def test_open_and_closed(key, open_, radiation):
    z = np.random.default_rng(3662026).uniform(0.0, 6.0, 321)
    # The ordinary zero-radiation comoving call uses an analytic function.
    hit = radiation or key != "comoving_distance"
    compare(
        key, z, make=lambda: model(open_=open_, radiation=radiation), expected=key if hit else False
    )


@pytest.mark.parametrize(
    "key,inner",
    [
        ("luminosity_distance", "comoving_distance"),
        ("angular_diameter_distance", "comoving_distance"),
        ("lookback_distance", "lookback_time"),
        ("comoving_transverse_distance", "comoving_distance"),
        ("comoving_volume", "comoving_distance"),
        ("differential_comoving_volume", "comoving_distance"),
        ("distmod", "comoving_distance"),
        ("age", False),
    ],
)
def test_derived_methods_and_public_state(key, inner):
    compare(key, np.linspace(0.05, 5.9, 72), expected=inner)


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize(
    "bad",
    [
        "list",
        "zero_dim",
        "empty",
        "strided",
        "masked",
        "unscaled",
        "other_unit",
        "metadata",
        "column_unit",
        "named_quantity",
        "masked_column",
        "annotated_column",
        "unusual",
        "bound",
        "tiny",
        "negative",
        "unaligned",
        "nan",
        "infinite",
        "f32_nan",
        "object",
    ],
)
def test_delegation(key, bad):
    z = np.linspace(0.012, 2.0, 64)
    if bad == "list":
        z = z.tolist()
    elif bad == "zero_dim":
        z = np.asarray(2.0)
    elif bad == "empty":
        z = z[:0]
    elif bad == "strided":
        z = z[::2]
    elif bad == "masked":
        z = np.ma.MaskedArray(z, mask=np.arange(z.size) % 3 == 1)
    elif bad == "unscaled":
        z = z * u.one
    elif bad == "other_unit":
        z = z * u.kg
    elif bad == "metadata":
        z = z.astype(np.dtype("f8", metadata={"survey": "DR12"}))
    elif bad == "column_unit":
        z = Column(z, unit=cu.redshift)
    elif bad == "named_quantity":
        z = z * cu.redshift
        z.info.name = "Z"
    elif bad == "masked_column":
        z = MaskedColumn(z, mask=z > 1)
    elif bad == "annotated_column":
        z = Column(z, meta={"source": "archive"})
    elif bad == "unusual":
        z = z.reshape(2, 32)
    elif bad == "bound":
        z[-1] = np.nextafter(6.0, 7.0)
    elif bad == "tiny":
        z[-1] = np.nextafter(1e-9, 0.0)
    elif bad == "negative":
        z[-1] = -0.03
    elif bad == "unaligned":
        z = np.ndarray((64,), dtype="f8", buffer=bytearray(8 * 64 + 1), offset=1)
        z[:] = 0.015
    elif bad == "nan":
        z[-1] = np.nan
    elif bad == "infinite":
        z[-1] = np.inf
    elif bad == "f32_nan":
        z = z.astype("f4")
        z[-1] = np.nan
    elif bad == "object":
        z = z.astype(object)
        z[-1] = "?"
    compare(key, z)


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize(
    "case", ["low_om", "high_om", "low_ode", "high_ode", "massive", "flat", "free", "custom"]
)
def test_other_models(case, key):
    def make():
        kw = dict(Tcmb0=2.725)
        if case == "low_om":
            return LambdaCDM(70, 0.10, 0.83, **kw)
        if case == "high_om":
            return LambdaCDM(70, 0.51, 0.47, **kw)
        if case == "low_ode":
            return LambdaCDM(70, 0.5, 0.44, **kw)
        if case == "high_ode":
            return LambdaCDM(70, 0.25, 0.88, **kw)
        if case == "massive":
            return LambdaCDM(70, 0.3, 0.68, m_nu=[0.1, 0.0, 0.0] * u.eV, **kw)
        if case == "flat":
            return FlatLambdaCDM(68, 0.3, **kw)
        if case == "free":
            return Planck18.clone(name="other")
        obj = model()
        object.__setattr__(obj, "_inv_efunc_scalar", lambda *args: 0.75)
        return obj

    compare(key, np.linspace(0.0, 5.0, 47), make=make)


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("bad", ["absent", "double_kw", "extra", "unknown", "invalid"])
def test_invalid_calls(key, bad):
    z = np.linspace(0.1, 5.0, 67)
    args, kwargs = {
        "absent": ((), {}),
        "double_kw": ((z,), {"z": z}),
        "extra": ((z, z, z), {}),
        "unknown": ((z,), dict(unexpected=1)),
        "invalid": (("invalid",), {}),
    }[bad]
    (cls, _), _warnings = compare(key, *args, **kwargs)
    assert issubclass(cls, Exception)


def test_endpoints_and_deprecation():
    z = np.linspace(0.1, 5.0, 64)
    compare("comoving_distance", 0.0, z, expected="comoving_distance")
    compare("comoving_distance", 0, z, expected="comoving_distance")
    compare("comoving_distance", 0.8, z)
    compare("comoving_distance", z, z[::-1])
    compare("comoving_distance", np.nan, z)
    _, notes = compare("lookback_time", z=z, expected="lookback_time")
    assert notes
    compare("absorption_distance", z=z)


@NATIVE
@pytest.mark.parametrize(
    "key,point", [("comoving_distance", 4.653042170273746), ("lookback_time", 4.75183463096455)]
)
def test_branch_neighbours(key, point):
    obj = model()
    fn = (
        (lambda z: obj._inv_efunc_scalar(z, *obj._inv_efunc_scalar_args))
        if key == KEYS[0]
        else obj._lookback_time_integrand_scalar
    )
    values = np.array([point - 1e-5, point + 1e-5])
    assert [quad(fn, 0, z, full_output=True)[2]["neval"] for z in values] == [21, 63]
    z = np.resize(values, 2050)
    compare(key, z, expected=key)
    z[-1] = point
    compare(key, z)
    assert rt._native.curved_integral_grid(z, *obj._inv_efunc_scalar_args, KEYS.index(key)) is None


def test_mutation_and_restoration():
    z = np.linspace(0.1, 5.0, 2048)
    m = model()
    before = tuple(vars(LambdaCDM))
    with rt.capture_dispatch() as calls, SCOPE():
        f = m.absorption_distance
        with SCOPE():
            a = f(z)
        b = f(z)
        assert not np.shares_memory(a, b) and not np.shares_memory(a, z)
        assert a.flags.owndata and a.flags.writeable
        assert snapshot(a) == snapshot(b)
        a[:] = 0.0
        assert np.all(b > 0)
        z[13] = 1.3
        c = f(z)
        assert b[13] != c[13]
    assert tuple(vars(LambdaCDM)) == before
    assert snapshot(c) == snapshot(m.absorption_distance(z))
    assert sum(calls.values()) == (3 if ACTIVE else 0)
    with SCOPE(), rt.capture_dispatch() as calls:
        assert snapshot(f(z)) == snapshot(c)
    assert not calls


def test_unmodified_class_in_other_contexts():
    model0 = model()
    z = np.linspace(0.1, 1.0, 40)
    original = model0.absorption_distance
    expected = snapshot(original(z))

    def call():
        with rt.capture_dispatch() as calls:
            assert snapshot(model0.absorption_distance(z)) == expected
        return calls

    with SCOPE(), ThreadPoolExecutor(max_workers=1) as pool:
        assert inspect.signature(model0.absorption_distance) == inspect.signature(original)
        assert not Context().run(call)
        assert not pool.submit(call).result()
        assert not pool.submit(copy_context().run, call).result()
        with rt.use_backend("astropy"):
            assert not call()
        with np.errstate(all="raise"):
            assert not call()
        assert bool(call()) == ACTIVE
    assert model0.absorption_distance == original


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "kernel",
        "quad",
        "converter",
        "helper",
        "overridden",
        "defaults",
        "policy",
        "flag",
        "disabled",
    ],
)
def test_live_changes(case, monkeypatch):
    z = np.linspace(0.1, 6.0, 4096)
    obj = model()
    ref = snapshot(obj.lookback_time(z))
    with SCOPE(), monkeypatch.context() as patch, rt.capture_dispatch() as calls:
        guard = nullcontext()
        if case == "kernel":
            patch.setattr(rt._native, "curved_integral_grid", None)
        elif case == "quad":
            patch.setattr(hook.base, "quad", lambda *a, **kw: quad(*a, **kw))
        elif case == "converter":
            prev = hook._SCALARS[0]
            patch.setattr(LambdaCDM, hook._INTEGRANDS[0], lambda *a, **kw: prev(*a, **kw))
        elif case == "helper":
            previous = hook._BODIES[1]
            patch.setattr(hook._VECTORS[1], "pyfunc", lambda *a: previous(*a))
        elif case == "overridden":
            patch.setitem(
                vars(obj), "_lookback_time_integrand_scalar", obj._lookback_time_integrand_scalar
            )
        elif case == "defaults":
            patch.setattr(quad, "__defaults__", tuple(list(quad.__defaults__)))
        elif case == "policy":
            guard = np.errstate(under="warn")
        elif case == "flag":
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
        elif case == "disabled":
            guard = rt.use_backend("astropy")
        with guard:
            assert snapshot(obj.lookback_time(z)) == ref
        assert not any(k[1] == "rust" for k in calls)
    with rt.capture_dispatch() as restore, SCOPE():
        assert snapshot(obj.lookback_time(z)) == ref
    assert sum(restore.values()) == 1 and next(iter(restore))[1] == "rust"


@NATIVE
def test_foreign_class_binding_and_exception(monkeypatch):
    names = hook._NAMES
    original = tuple(getattr(LambdaCDM, k) for k in names)
    with pytest.raises(RuntimeError, match="propagate"):
        with SCOPE():
            raise RuntimeError("propagate")
    assert all(getattr(LambdaCDM, k) is f for k, f in zip(names, original, strict=True))

    def other(*a):
        return 13

    with monkeypatch.context() as patch:
        patch.setattr(LambdaCDM, names[1], other)
        with SCOPE():
            assert getattr(LambdaCDM, names[1]) is other
            assert names[0] not in vars(LambdaCDM)
    try:
        with SCOPE():
            setattr(LambdaCDM, names[2], other)
        assert getattr(LambdaCDM, names[2]) is other
        assert all(k not in vars(LambdaCDM) for k in names[:2])
    finally:
        if vars(LambdaCDM).get(names[2]) is other:
            delattr(LambdaCDM, names[2])


@pytest.mark.parametrize("kind", [0, 1, 2])
def test_native_grid_guards(kind):
    z = np.linspace(0.0, 6.0, 80)
    rate = model()._inv_efunc_scalar_args
    f = rt._native.curved_integral_grid
    for bad in (np.empty(0), z[::2], np.r_[z, np.nan], np.r_[z, -1.0e-60], np.r_[z, 6.1]):
        before = snapshot(bad)
        assert f(bad, *rate, kind) is None
        assert snapshot(bad) == before
    assert f(z, *rate, 3) is None
    for params in (
        (0.8, 0.2, 0.0, 0.0),
        (0.25, 0.65, 0.1, 0.01),
        (0.3, 0.65, 0.0, 0.0),
        (0.3, 0.45, 0.25, 0.0),
        (0.3, np.inf, 0.06, 0.0),
        (0.3, 0.66, np.nan, 0.0),
    ):
        assert f(z, *params, kind) is None
    if rt._native.short_stack_fp_supported():
        result = f(z, *rate, kind)
        assert result.dtype == float and not np.shares_memory(result, z)
        z.fill(-1.0)
        assert np.all(result >= 0.0)


def test_scoped_script_and_reference_import(tmp_path):
    script = tmp_path / "lookback.py"
    script.write_text("""import numpy as np
from astropy.cosmology import LambdaCDM
m = LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255)
z = np.linspace(0.0, 6.0, 125)
for result in [m.lookback_time(z), m.comoving_distance(z), m.absorption_distance(z)]:
    print(type(result),getattr(result,"unit",None),np.asarray(result).tobytes().hex())
print(tuple(vars(m)))
""")
    env = {k: v for k, v in os.environ.items() if k != "RASTROPY_DISABLE_ACCELERATION"}

    def run(*args):
        return subprocess.run(
            [sys.executable, "-B", *args, str(script)],
            env=env,
            text=True,
            capture_output=True,
            check=True,
        )

    out = tmp_path / "dispatch.json"
    a = run()
    b = run("-m", "rastropy", "--scope", "curved-distances", "--audit-file", str(out))
    assert (a.stdout, a.stderr) == (b.stdout, b.stderr)
    rows = json.loads(out.read_text())["rastropy_dispatch"]
    if ACTIVE:
        assert {r["operation"] for r in rows} == set(hook._LABELS)
        assert all(r["calls"] == 1 and r["backend"] == "rust" for r in rows)
    else:
        assert not rows


@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("kind", ["vector", "quantity", "column", "table"])
@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_catalog_fields(key, kind, dtype):
    z = np.linspace(0.1, 3.0, 68).astype(dtype)
    if kind == "column":
        z = Column(z, name="Z", description="measured redshift", format=".3f")
    if kind == "table":
        table = Table({"Z": z})
        z = table["Z"]
    if kind == "quantity":
        z = u.Quantity(z, cu.redshift, copy=False)
    z.flags.writeable = False
    compare(key, z, expected=key)
    if kind == "table":
        assert z.parent_table is table


@pytest.mark.parametrize("attached", [True, False])
@pytest.mark.parametrize("warm", [True, False])
def test_absorption_column_state(attached, warm):
    records = []
    for scope in (nullcontext, SCOPE):
        col = Column(np.linspace(0.02, 5.0, 49), name="Z", description="sample", format=".3f")
        table = Table([col]) if attached else None
        src = table["Z"] if attached else col
        if warm:
            src.info.name
            src.meta
        initial = snapshot(src)
        with scope(), rt.capture_dispatch() as calls:
            result = model().absorption_distance(src)
        if ACTIVE and scope is SCOPE:
            assert {k[1] for k in calls} == {"rust"}
        assert snapshot(src) == initial
        assert src.parent_table is table
        assert type(result) is Column and result.parent_table is None
        assert result.flags.owndata and not np.shares_memory(src, result)
        cold = snapshot(result)
        info = result.info
        assert info is not src.info and info._parent_ref() is result
        assert result.indices is not src.indices and result.meta is not src.meta
        records.append(
            (cold, snapshot(result), info.name, info.format, info.description, info.unit)
        )
        result.meta["changed"] = True
        result.name = "X"
        result[:] = 0.0
        assert src.meta == {} and src.name == "Z" and np.all(src > 0)
    assert records[0] == records[1]


def test_dispatch_after_model_and_array_changes():
    x = np.linspace(0.0, 6.0, 100)
    z = np.tile(x, 80)
    previous = []
    for obj in (model(), model(open_=False), model(radiation=False)):
        control = obj.absorption_distance(z)
        with SCOPE(), rt.capture_dispatch() as calls:
            value = obj.absorption_distance(z)
        if ACTIVE:
            assert next(iter(calls))[1] == "rust"
        assert snapshot(value) == snapshot(control)
        assert all(not np.array_equal(v, value) for v in previous)
        previous.append(value)
        z[1] += 0.01
