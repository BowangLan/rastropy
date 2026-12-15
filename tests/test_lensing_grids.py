"""Independent original lenstronomy interpolation, state and refusal cases."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM

import rastropy as rt
from rastropy import _flat_distance as impl
from rastropy import _native

pytest.importorskip("lenstronomy")
from lenstronomy.Cosmo import _cosmo_interp_astropy_v5 as scalar  # noqa: E402
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp  # noqa: E402

FAST = impl._SUPPORTED and _native.short_stack_fp_supported()


def observe(x):
    f = x._comoving_distance_interpolation_func
    z = f.x[:: max(1, len(f.x) // 30)]
    arrays = (f.x, f.y, f._y, f(z), f(z[:-1] * 0.25 + z[1:] * 0.75))
    meta = []
    for a in arrays:
        meta.append((type(a), type(a.base), a.flags.num, a.strides, a.shape, a.dtype, a.tobytes()))
    distances = (x.angular_diameter_distance(z), x.comoving_transverse_distance(z))
    assert x._cosmo is x._comoving_interp._cosmo
    with pytest.raises(ValueError) as exc:
        f(f.x[-1] + 1)
    return (
        type(x),
        type(f),
        list(vars(x)),
        list(vars(x._cosmo)),
        meta,
        str(exc.value),
        np.shares_memory(f.y, f._y),
        [(type(a), a.dtype, str(a.unit), a.value.tobytes()) for a in distances],
    )


@pytest.mark.parametrize("h0,om", [(1, 0.0), (70, 0.3), (200, 1.0), (67.9, 0.913)])
@pytest.mark.parametrize("n,stop", [(16, 4.0), (100, 3.0), (31, 1), (255, 12.0), (1024, 0.1)])
def test_grid_and_every_distance(h0, om, n, stop):
    def run():
        return CosmoInterp(FlatLambdaCDM(h0, om), z_stop=stop, num_interp=n)

    expected = observe(run())
    original = CosmoInterp._interpolate_comoving_distance
    with rt.accelerate_lensing() as scope, rt.capture_dispatch() as calls:
        first = run()
        assert observe(first) == expected
        first._comoving_distance_interpolation_func.y[:] = -1
        second = run()
        assert observe(second) == expected
    assert scope.restored and CosmoInterp._interpolate_comoving_distance is original
    assert scope.hits == calls[impl._LENS, "rust", ""] == 2 * int(FAST)
    assert scope.hits + scope.fallbacks == 2


@pytest.mark.parametrize("n,stop", [(1, 3.0), (15, 0.25), (16, 4.1), (200, 13), (20, 1e-10)])
def test_delegation(n, stop):
    def run():
        return observe(CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=stop, num_interp=n))

    expected = run()
    with rt.accelerate_lensing() as scope:
        assert run() == expected
    assert scope.fallbacks == 1 and scope.hits == 0


def test_custom_parameters_context_and_late_edits(monkeypatch):
    class Child(FlatLambdaCDM):
        pass

    def run(c):
        return observe(CosmoInterp(c, z_stop=3, num_interp=40))

    a, b, c = Child(70, 0.3), FlatLambdaCDM(70, 0.3, Tcmb0=2.7), FlatLambdaCDM(70, 0.3)
    ref = [run(x) for x in (a, b, c)]
    with rt.accelerate_lensing() as scope:
        assert run(a) == ref[0] and run(b) == ref[1]
        with rt.use_backend("astropy"):
            assert run(c) == ref[2]
        assert Context().run(run, c) == ref[2]
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(copy_context().run, run, c).result() == ref[2]
        counts = []

        def simulated(*args, **kwargs):
            counts.append(args)
            return 0.25, 0.0

        monkeypatch.setattr(scalar, "quad", simulated)
        assert run(c) != ref[2] and len(counts) == 40
        assert scope.hits == 0 and scope.fallbacks == 4
        with pytest.raises(RuntimeError), rt.accelerate_lensing():
            pass
    assert scope.restored


def test_errors_and_competing_edit():
    def fail():
        with pytest.raises(TypeError) as e:
            CosmoInterp(FlatLambdaCDM(70, 0.3), z_stop=2, num_interp=10.5)
        return str(e.value)

    prior = fail()
    original = CosmoInterp._interpolate_comoving_distance
    with pytest.raises(ZeroDivisionError), rt.accelerate_lensing() as scope:
        assert fail() == prior
        raise ZeroDivisionError
    assert scope.restored
    with pytest.raises(RuntimeError, match="replaced"), rt.accelerate_lensing() as scope:
        CosmoInterp._interpolate_comoving_distance = original
    assert CosmoInterp._interpolate_comoving_distance is original and not scope.restored
