"""Pixel geometry, downstream state, aliases and failure behavior at image edges."""

import inspect
import itertools
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

import numpy as np
import pytest
from astropy import nddata as nd
from astropy.wcs import WCS

import rastropy as rt
from rastropy import nddata as fast
from rastropy.nddata import utils

original = nd.overlap_slices


def snapshot(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
            result = tuple(
                tuple((type(s.start), s.start, type(s.stop), s.stop, s.step) for s in side)
                for side in value
            )
        except Exception as e:
            result = (type(e), e.args, type(e.__cause__))
    return result, [(w.category, str(w.message)) for w in seen]


def test_public_alias_and_selection(monkeypatch):
    assert fast.Cutout2D is nd.Cutout2D
    assert fast.utils is utils and utils.overlap_slices is fast.overlap_slices
    assert inspect.signature(original) == inspect.signature(utils.overlap_slices)
    assert utils.__all__ == nd.utils.__all__
    args = ((10, 11), (3, 5), (0.25, 6.0))
    ref = original(*args)
    with rt.capture_dispatch() as calls:
        assert fast.overlap_slices(*args) == ref
        with rt.use_backend("astropy"):
            assert fast.overlap_slices(*args) == ref
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
        assert fast.overlap_slices(*args) == ref
    assert sum(calls.values()) == int(utils._SUPPORTED and rt._native.short_stack_fp_supported())


@pytest.mark.parametrize("mode", ["partial", "trim", "strict"])
@pytest.mark.parametrize("method", [np.ceil, np.floor, np.round, np.rint])
def test_grid(mode, method):
    for shape, width in [((1, 1), (1, 1)), ((3, 9), (4, 6)), ((6, 5), (3, 5)), ((5, 5), (9, 11))]:
        points = [-6.0, -2.0, -0.5, 0, 0.5, 1.5, 4.0, 6.5, 10]
        points.extend(np.nextafter(i, j) for i in (-0.5, 0.5, 1.5) for j in (-np.inf, np.inf))
        for p in itertools.product(points, points):

            def call(f):
                return f(shape, width, p, mode, limit_rounding_method=method)

            assert snapshot(lambda: call(original)) == snapshot(lambda: call(fast.overlap_slices))


@pytest.mark.parametrize(
    "args",
    [
        ((3, 7), (0, 0), (0, 0)),
        ((1, 1), (-2, 1), (0, 0)),
        ((4, 7), (3, 4), (1.0, np.nan)),
        ((5, 7), (9, 2), (np.inf, 1)),
        ((4, 3), (5, 6), (5, 6), "unknown"),
        ((8, 8), (3, 3), (0.0, np.float32(0.5))),
        ((5, 7), (1, 2), (10**1000, 0)),
        ((5, 7), (3, 3), [4, 1]),
        (9, 3, 0.5),
        ((4, 4, 4), (2, 2, 2), (0, 0, 0)),
        ((4, 4), (3,), (1, 2)),
        ((4, 6), (2, 2), (-1, 3), "strict"),
        ((np.int64(5), 7), (4, 2), (3, 2)),
        ((5, 7), np.array([3, 3]), (1, 1)),
        ((5, 7), (1, 1), (-1, 7), "strict"),
        ((5, 7), (2, 2), (1.0, 0.5), "strict"),
    ],
)
def test_unusual_calls_and_order(args):
    assert snapshot(lambda: fast.overlap_slices(*args)) == snapshot(lambda: original(*args))


def test_callback_order():
    def evaluate(f):
        seen = []

        def method(z):
            seen.append(z)
            if len(seen) == 2:
                raise TypeError("unrepresentable")
            return int(z)

        return snapshot(lambda: f((7, 9), (4, 4), (2.5, 3.7), limit_rounding_method=method)), seen

    assert evaluate(fast.overlap_slices) == evaluate(original)


@pytest.mark.parametrize("mode", ["partial", "trim", "strict"])
@pytest.mark.parametrize("copy", [True, False])
@pytest.mark.parametrize("pos", [(0.3, 0.5), (4.5, 6.0), (7.5, 9.5), (-7.0, -10.0)])
def test_astropy_cutout_state(mode, pos, copy):
    def exercise(scope):
        a = np.arange(120.0, dtype=float).reshape(12, 10)[:, ::-1]
        w = WCS(naxis=2)
        w.wcs.crpix = (4.0, 6.0)
        with rt.accelerate_cutouts() if scope else nullcontext():
            try:
                b = nd.Cutout2D(a, pos, (5, 6), mode=mode, copy=copy, wcs=w)
            except (nd.NoOverlapError, nd.PartialOverlapError) as e:
                return type(e), e.args
        result = (
            b.data.tobytes(),
            b.data.strides,
            b.data.flags.num,
            b.shape,
            b.shape_input.tolist(),
            b.slices_original,
            b.slices_cutout,
            b.input_position_original,
            b.input_position_cutout,
            b.origin_original,
            b.origin_cutout,
            b.center_original,
            b.center_cutout,
            b.bbox_original,
            b.bbox_cutout,
            b._origin_original_true,
            b.wcs.wcs.crpix.tolist(),
            b.wcs.array_shape,
            b.wcs is w,
            w.wcs.crpix.tolist(),
            np.shares_memory(b.data, a),
        )
        b.data[:] = -7.0
        return result, a.tobytes()

    assert exercise(False) == exercise(True)


def test_padding_failure_and_overlapping_in_place_add():
    def exercise(scope):
        a = np.arange(48).reshape(6, 8)
        with rt.accelerate_cutouts() if scope else nullcontext():
            with pytest.raises(ValueError) as e:
                nd.extract_array(a, (5, 5), (0, 0))
            cut, pos = nd.extract_array(a, (4, 5), (0.5, 0), fill_value=-1, return_position=True)
            out = nd.add_array(a, a[:4, :5], (2.5, 2))
        return e.value.args, cut.tobytes(), pos, out is a, a.tobytes()

    assert exercise(False) == exercise(True)


def test_scope_exception_nesting_and_threads():
    with pytest.raises(RuntimeError, match="exit"), rt.accelerate_cutouts():
        wrapper = nd.overlap_slices
        with rt.accelerate_cutouts():
            assert nd.utils.overlap_slices is wrapper

        def background():
            with rt.capture_dispatch() as calls, rt.accelerate_cutouts():
                nd.extract_array(np.ones((8, 8)), (3, 3), (3, 3))
            return calls

        with ThreadPoolExecutor(1) as t:
            assert not t.submit(background).result()
        raise RuntimeError("exit")
    assert nd.overlap_slices is nd.utils.overlap_slices is original
    with rt.capture_dispatch() as calls:
        wrapper((8, 8), (3, 3), (3, 3))
    assert not calls
