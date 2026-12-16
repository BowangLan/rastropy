"""Compare the original SciPy interpolation and Quantity operations on real grids."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM

import rastropy as rt

pytest.importorskip("lenstronomy")
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp  # noqa: E402

from rastropy import _lensing_distances as impl  # noqa: E402

pytestmark = pytest.mark.skipif(not impl._standard(), reason="requires pinned lensing consumer")


@pytest.fixture
def lens(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    return CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=3.0, num_interp=100)


def observe(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            v = fn(*args, **kwargs)
        except (ValueError, TypeError, AttributeError, ArithmeticError) as err:
            data = type(err), str(err), type(err.__cause__)
        else:
            data = (
                type(v),
                v.dtype,
                v.shape,
                v.strides,
                v.unit is u.Mpc,
                tuple(vars(v)),
                v.flags.num,
                type(v.base),
                v.base.flags.num,
                type(v.base.base),
                np.asarray(v).tobytes(),
            )
    return data, [(w.category, str(w.message)) for w in seen]


def grid(f):
    return tuple(
        (k, id(a), a.flags.num, a.strides, a.tobytes())
        for k in ("x", "y", "_y")
        for a in [getattr(f, k)]
    )


def test_intervals_knots_reversed_and_fresh_results(lens):
    f = lens._comoving_distance_interpolation_func
    rng = np.random.default_rng(281)
    z = np.concatenate(
        [f.x, np.nextafter(f.x[1:], 0), np.nextafter(f.x[:-1], 3), rng.uniform(0, 3, 400)]
    )
    before = grid(f)

    def run():
        one, two = lens.angular_diameter_distance, lens.angular_diameter_distance_z1z2
        return [
            (
                observe(one, a),
                observe(one, z=float(b)),
                observe(two, a, b),
                observe(two, float(b), z2=a),
                observe(two, z1=a, z2=a),
            )
            for a, b in zip(z, z[::-1], strict=True)
        ]

    stock = run()
    with rt.accelerate_lensing_distances():
        with rt.capture_dispatch() as calls:
            assert run() == stock
        assert sorted(calls.values()) == [2 * len(z), 3 * len(z)]
        assert all(k[1] == "rust" for k in calls)
        a = lens.angular_diameter_distance(1)
        b = lens.angular_diameter_distance_z1z2(0, 1)
        assert a == b and not np.shares_memory(a, b)
        a[...] = 0 * u.Mpc
        assert b.value > 0
    assert before == grid(f)


@pytest.mark.parametrize(
    "pair,args,kwargs",
    [
        (False, (), {}),
        (False, (0.3,), {"z": 1}),
        (False, (3.0001,), {}),
        (False, (np.nextafter(3.0, 4.0),), {}),
        (False, (-np.nextafter(0.0, 1.0),), {}),
        (False, (np.inf,), {}),
        (False, (np.nan,), {}),
        (False, ("0.25",), {}),
        (False, (np.array([0.3, 1.0]),), {}),
        (False, (np.array([2.0, 4.0]),), {}),
        (False, (True,), {}),
        (False, (np.float32(0.3),), {}),
        (True, (-0.1, 3.1), {}),
        (True, (0.0,), {}),
        (True, (0.0, 0.3), {"z2": 2.0}),
        (True, (np.array([0.1, 0.2]), np.array([1.0, 2.0])), {}),
        (True, (0.0, 0.3), {"other": 0}),
        (True, (0.0, float("nan")), {}),
    ],
)
def test_reference_inputs_and_failures(lens, pair, args, kwargs):
    method = impl._NAMES[int(pair)]
    stock = observe(getattr(lens, method), *args, **kwargs)
    with rt.capture_dispatch() as calls, rt.accelerate_lensing_distances():
        assert observe(getattr(lens, method), *args, **kwargs) == stock
    assert list(calls.values()) == [1] and next(iter(calls))[1] == "astropy"


@pytest.mark.parametrize(
    "edit",
    [
        "y",
        "x",
        "duplicate",
        "negative",
        "bad_end",
        "nonfinite",
        "callback",
        "method",
        "curved",
        "override",
        "lookup",
        "shape",
    ],
)
def test_read_current_grid_and_respect_edits(lens, edit, monkeypatch):
    f = lens._comoving_distance_interpolation_func
    stock = type(lens).angular_diameter_distance
    old = stock(lens, 0.75)
    with rt.accelerate_lensing_distances():
        assert lens.angular_diameter_distance(0.75) == old
        if edit == "x":
            f.x[25] += 0.005
        elif edit == "y":
            f.y[25] *= 1.5
        elif edit == "duplicate":
            f.x[23] = f.x[24]
        elif edit == "negative":
            f.y[25] = -2
        elif edit == "bad_end":
            f.x[-1] = 0
        elif edit == "nonfinite":
            f.y[25] = np.nan
        elif edit == "callback":
            f._call = lambda self, x: x * 77
        elif edit == "method":
            monkeypatch.setattr(type(f), "_evaluate", lambda self, x: x * 6)
        elif edit == "curved":
            lens.Ok0 = 0.001
            lens.k = 1.0e-6 / u.Mpc**2
            lens._abs_sqrt_k = np.sqrt(lens.k)
        elif edit == "override":
            lens._comoving_distance_interp = lambda z: np.asarray(z) * 3
        elif edit == "lookup":
            monkeypatch.setattr(np, "interp", lambda x, xp, fp: 2 * x)
        elif edit == "shape":
            f._y_extra_shape = (1,)
        expected = observe(stock, lens, 0.75)
        with rt.capture_dispatch() as calls:
            assert observe(lens.angular_diameter_distance, 0.75) == expected
        assert next(iter(calls))[1] == ("rust" if edit in ("x", "y") else "astropy")
        if edit in ("x", "y"):
            assert lens.angular_diameter_distance(0.75) != old


def test_composed_scopes_and_ownership():
    def make():
        return CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=3.0, num_interp=100)

    expected = observe(make().angular_diameter_distance, 1.0)
    saved = [getattr(CosmoInterp, k) for k in impl._NAMES]

    def run():
        with rt.capture_dispatch() as calls:
            assert observe(lens.angular_diameter_distance, 1.0) == expected
        return calls

    with (
        pytest.raises(RuntimeError, match="abort"),
        rt.accelerate_lensing() as grid_scope,
        rt.accelerate_flat_models(),
        rt.accelerate_hubble_scales(),
        rt.accelerate_lensing_distances(),
    ):
        make()
        lens = make()
        assert grid_scope.hits == 2
        with rt.accelerate_lensing_distances():
            assert next(iter(run()))[1] == "rust"
        assert not Context().run(run)
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(copy_context().run, run).result()
        with rt.use_backend("astropy"):
            assert run() == {}
        with np.errstate(under="raise"):
            assert next(iter(run()))[1] == "astropy"
        raise RuntimeError("abort")
    assert saved == [getattr(CosmoInterp, k) for k in impl._NAMES]


def test_replacement_survives_exit(monkeypatch):
    old = CosmoInterp.angular_diameter_distance
    monkeypatch.setattr(CosmoInterp, "angular_diameter_distance", old)
    with rt.accelerate_lensing_distances():
        CosmoInterp.angular_diameter_distance = replacement = object()
    assert CosmoInterp.angular_diameter_distance is replacement
