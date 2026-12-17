"""Differential checks against the radio tutorial's spectral-cube release."""

import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import astropy.units as u
import numpy as np
import pytest
from astropy.wcs import WCS

import rastropy as rt

sc = pytest.importorskip("spectral_cube")
from spectral_cube import _moments, cube_utils  # noqa: E402

from rastropy import _cube_moments as engine  # noqa: E402

pytestmark = pytest.mark.skipif(
    sc.__version__ != "0.7.0"
    or np.__version__ != "2.5.5"
    or not rt._native.short_stack_fp_supported(),
    reason="locked radio profile",
)


def make_cube(dtype=">f4", n=17, cut=False, missing=False, cancel=False, reversed_axis=False):
    w = WCS(naxis=3)
    w.wcs.ctype = ["GLON-TAN", "GLAT-TAN", "VRAD"]
    w.wcs.crpix = [2.0, 3.0, 2.0]
    w.wcs.crval = [302.0, -45.0, -17904.0]
    w.wcs.cdelt = [-0.1, 0.1, -2351.9287 if reversed_axis else 2351.9287]
    w.wcs.cunit = ["deg", "deg", "m/s"]
    w.wcs.set()
    data = np.random.default_rng(300).uniform(0.01, 19.0, (n, 7, 9)).astype(dtype)
    data[::3, 2, 2] = np.nan
    data[0, 2, 3] = np.inf
    data[1, 2, 3] = -np.inf
    data[0, 3, 4] = -0.0
    if missing:
        data[:, 3, 3] = np.nan
    if cancel:
        data[:, 4, 4] = 0
        data[:2, 4, 4] = [1.0, -1.0]
    mask = sc.LazyMask(np.isfinite, data=data, wcs=w)
    cube = sc.SpectralCube(data=data, wcs=w, mask=mask, meta={"BUNIT": "K", "observer": "test"})
    if cut:
        cube = cube[:, 1:-1, 1:-1]
    return cube.with_spectral_unit(u.km / u.s)


def array(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, np.asarray(a).tobytes()


def cache(cube):
    return (
        [
            (func.__name__, args, tuple(map(array, v)) if isinstance(v, tuple) else repr(v))
            for (func, args), v in cube._cache.items()
        ],
        len(cube._mask._wcs_whitelist),
        cube._wcs in cube._mask._wcs_whitelist,
    )


def run(cube, how, order, active):
    before = array(cube._data)
    out = []
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_spectral_cube() if active else nullcontext(),
    ):
        for _ in range(2):
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always")
                result = cube.moment(order=order, how=how)
                warnings_seen = [(w.category, str(w.message), w.filename, w.lineno) for w in seen]
            chain = []
            base = result
            while isinstance(base, np.ndarray):
                chain.append((type(base), base.flags.num, base.shape, base.strides))
                base = base.base
            out.append(
                (
                    array(result),
                    result.unit,
                    repr(result.meta),
                    result.header.tostring(),
                    result.wcs.to_header().tostring(),
                    array(result.mask.include()),
                    chain,
                    warnings_seen,
                    cache(cube),
                )
            )
            assert not np.shares_memory(result.value, cube._data)
            result.value[:] = 0
    assert before == array(cube._data)
    return out, calls


@pytest.mark.parametrize("how", ["auto", "cube", "slice", "ray"])
@pytest.mark.parametrize("order", range(3))
@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_fits_products_and_state(how, order, dtype):
    def example():
        return make_cube(dtype, n=129, cut=dtype.startswith(">"), reversed_axis=dtype.endswith("4"))

    expected, _ = run(example(), how, order, False)
    seen, calls = run(example(), how, order, True)
    assert seen == expected
    method = "cube" if how == "auto" else how
    key = (f"spectral_cube.moment_{method}wise", "rust", str(order))
    assert calls[key] == 2


@pytest.mark.parametrize("how", ["auto", "slice", "ray"])
@pytest.mark.parametrize("order", range(3))
@pytest.mark.parametrize("kind", ["missing", "cancel"])
def test_nan_spectrum_or_cancellation(kind, how, order):
    opts = {kind: True}
    expected, _ = run(make_cube(**opts), how, order, False)
    seen, calls = run(make_cube(**opts), how, order, True)
    assert seen == expected
    hit = order == 0 or (how == "ray" and kind == "missing")
    assert any(k[1] == "rust" for k in calls) is hit


@pytest.mark.parametrize("how", ["cube", "slice", "ray"])
@pytest.mark.parametrize("order", range(3))
def test_mask_wcs_failure_cache_and_recovery(how, order):
    def attempt(active):
        cube = make_cube()
        mask = cube._mask
        mask._wcs_whitelist.clear()
        good = mask._wcs
        mask._wcs = good.deepcopy()
        mask._wcs.wcs.crpix[0] += 2
        before = array(cube._data)
        hooks = tuple(getattr(_moments, name) for name in engine._METHODS)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            with pytest.raises(ValueError, match="WCS does not match mask WCS") as caught:
                with rt.accelerate_spectral_cube() if active else nullcontext():
                    cube.moment(order=order, how=how)
            error = (type(caught.value), caught.value.args)
            messages = [(w.category, str(w.message), w.filename, w.lineno) for w in seen]
        assert hooks == tuple(getattr(_moments, name) for name in engine._METHODS)
        assert array(cube._data) == before and not mask._wcs_whitelist
        failed = cache(cube)
        mask._wcs = good
        products, counts = run(cube, how, order, active)
        assert cube._wcs in mask._wcs_whitelist
        if active:
            assert counts[f"spectral_cube.moment_{how}wise", "rust", str(order)] == 2
        return error, messages, failed, products

    assert attempt(True) == attempt(False)


def test_unusual_inputs_and_progress_defer(monkeypatch):
    cube = make_cube()
    assert engine._eligible(cube, 0, 0, False, 0)
    with rt.accelerate_spectral_cube(), rt.capture_dispatch() as calls:
        for opts in (
            {"order": True},
            {"order": np.int32(1)},
            {"axis": 1},
            {"order": 3, "axis": 2},
            {"how": "ray", "progressbar": True},
            {"how": "slice", "progressbar": True},
        ):
            cube.moment(**opts)
        with pytest.raises(TypeError, match="unexpected keyword"):
            cube.moment(0, how="cube", invalid=True)
        assert isinstance(cube.moment(how="invalid"), ValueError)
        with np.errstate(invalid="raise"):
            with pytest.raises(FloatingPointError):
                make_cube(missing=True).moment1()
        with rt.use_backend("astropy"):
            cube.moment0()
        with monkeypatch.context() as patch:
            patch.setattr(cube_utils, "MEMORY_THRESHOLD", 1)
            assert not engine._eligible(cube, 0, 0, False, 0)
        assert not any(k[1] == "rust" for k in calls)


@pytest.mark.parametrize("change", ["mask", "separate", "strides", "input", "subclass", "instance"])
def test_live_mask_and_input_contract(change):
    cube = make_cube()
    if change == "mask":
        cube._mask._function = lambda x: x > 5
    elif change == "separate":
        cube._mask._data = np.full_like(cube._data, np.nan)
    elif change == "strides":
        cube._mask._data = np.broadcast_to(cube._data[:, :1, :], cube.shape)
    elif change == "input":
        cube._data = cube._data[:, :, ::-1]
    elif change == "subclass":

        class Other(type(cube._mask)):
            pass

        cube._mask.__class__ = Other
    elif change == "instance":
        cube._get_filled_data = lambda: np.ones(cube.shape)
    expected = cube.moment0()
    with rt.accelerate_spectral_cube(), rt.capture_dispatch() as calls:
        assert array(cube.moment0()) == array(expected)
    assert calls["spectral_cube.moment_cubewise", "astropy", "reference"] == 1


@pytest.mark.parametrize("method", ["linewidth_sigma", "linewidth_fwhm"])
@pytest.mark.parametrize("how", ["auto", "slice", "ray"])
def test_linewidth_keeps_original_strategy_and_invalid_policy(method, how):
    def observe():
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            result = getattr(make_cube(), method)(how=how)
            return (
                array(result),
                result.unit,
                result.header.tostring(),
                [(w.category, str(w.message)) for w in seen],
            )

    policy = np.geterr()
    expected = observe()
    with rt.accelerate_spectral_cube(), rt.capture_dispatch() as calls:
        assert observe() == expected
    # In 0.7.0 FWHM calls linewidth_sigma without forwarding how.
    selected = "cube" if how == "auto" or method == "linewidth_fwhm" else how
    assert calls[f"spectral_cube.moment_{selected}wise", "rust", "2"] == 1
    assert policy == np.geterr()


def test_live_data_not_memoized():
    cube = make_cube()
    with rt.accelerate_spectral_cube(), rt.capture_dispatch() as calls:
        first = cube.moment0()
        cube._data[0, 0, 0] = np.nan
        second = cube.moment0()
        assert first[0, 0] != second[0, 0]
        assert calls["spectral_cube.moment_cubewise", "rust", "0"] == 2
    assert array(second) == array(cube.moment0())


def test_failed_validation_and_cache_order():
    def observe():
        cube = make_cube()
        cube._mask._wcs = cube._wcs.deepcopy()
        cube._mask._wcs.wcs.crpix[0] += 100
        cube._mask._wcs_whitelist.clear()
        with pytest.raises(ValueError) as raised:
            cube.moment1()
        return str(raised.value), cache(cube)

    ref = observe()
    with rt.accelerate_spectral_cube():
        assert observe() == ref


def test_scope_unwind_thread_and_external_rebinding(monkeypatch):
    cube = make_cube()
    original = _moments.moment_cubewise
    with pytest.raises(RuntimeError, match="unwind"), rt.capture_dispatch() as calls:
        with rt.accelerate_spectral_cube():
            assert threading.current_thread() is threading.main_thread()
            with rt.accelerate_spectral_cube():
                cube.moment0()
            with ThreadPoolExecutor(1) as pool:
                pool.submit(copy_context().run, cube.moment0).result()
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            cube.moment0()
            assert calls["spectral_cube.moment_cubewise", "rust", "0"] == 1
            raise RuntimeError("unwind")
    assert _moments.moment_cubewise is original
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION")

    def other(*args, **kwargs):
        return original(*args, **kwargs)

    try:
        with rt.accelerate_spectral_cube():
            _moments.moment_cubewise = other
        assert _moments.moment_cubewise is other
        with rt.accelerate_spectral_cube():
            assert _moments.moment_cubewise is other
    finally:
        _moments.moment_cubewise = original
