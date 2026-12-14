"""Independent public Astropy calls, object state and observable storage."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context
from itertools import product

import numpy as np
import pytest
from astropy.stats import SigmaClip, SigmaClippedStats
from rastropy_storage_test_helpers import backend_count, outcome, same_array, snapshot

import rastropy as r
from rastropy import _native

REDUCERS = list(product(("mean", "median"), ("std", "mad_std")))


def _fixture(layout, n=2048):
    a = np.random.default_rng(n).normal(2, 4, n)
    a[::37] += 150
    a[1::41] -= 80
    if layout == "flat":
        return a
    a = a.reshape(-1, 32)
    if layout == "readonly":
        a.flags.writeable = False
    if layout == "strided":
        return np.repeat(a, 2, axis=1)[::-1, 1::2]
    if layout == "fortran":
        return np.asfortranarray(a)
    if layout == "endian":
        return a.astype(">f8")
    if layout == "unaligned":
        b = np.ndarray(a.shape, dtype="f8", buffer=bytearray(a.nbytes + 1), offset=1)
        b[:] = a
        return b
    if layout == "nomask":
        return np.ma.MaskedArray(a)
    if layout in {"mask", "hard", "locked", "mask_slice"}:
        mask = np.arange(a.size).reshape(a.shape) % 13 == 0
        a[mask] = np.nan
        data = np.ma.MaskedArray(a, mask=mask, hard_mask=layout == "hard", fill_value=-99)
        if layout == "locked":
            data._mask.flags.writeable = False
        if layout == "mask_slice":
            return data[::-1, ::2]
        return data
    return a


def _state(clip):
    def scalar(value):
        return type(value), np.asarray(value).tobytes()

    return (
        scalar(clip._min_value),
        scalar(clip._max_value),
        type(clip._niterations),
        clip._niterations,
        repr(clip),
    )


def _storage(a):
    if type(a) is not np.ma.MaskedArray:
        return snapshot(a)
    return (
        snapshot(a),
        snapshot(a.data),
        snapshot(a._mask),
        a.hardmask,
        a._sharedmask,
        a.fill_value,
    )


def _observe(clip, data, masked, copy):
    result, failure, warnings = outcome(
        lambda: clip(data, masked=masked, copy=copy, return_bounds=True)
    )
    record = (failure, warnings, _state(clip), _storage(data))
    if failure is not None:
        return record
    out, low, high = result
    assert low is clip._min_value and high is clip._max_value
    record += (
        _storage(out),
        np.shares_memory(data, out),
        np.shares_memory(np.ma.getmask(data), np.ma.getmask(out)),
    )
    if out.size and out.flags.writeable:
        np.asarray(out).flat[0] = 5.25
    if masked and out.size and out._mask.flags.writeable:
        out._mask.flat[0] = ~out._mask.flat[0]
    return (*record, _storage(data), _storage(out))


@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("copy,masked", list(product((True, False), repeat=2)))
@pytest.mark.parametrize(
    "layout",
    [
        "flat",
        "readonly",
        "strided",
        "fortran",
        "endian",
        "unaligned",
        "mask",
        "hard",
        "locked",
        "mask_slice",
        "nomask",
    ],
)
def test_observed_state_and_storage(center, scale, copy, masked, layout):
    args = dict(cenfunc=center, stdfunc=scale, sigma_lower=2.7, sigma_upper=2.3)
    reference, candidate = SigmaClip(**args), SigmaClip(**args)
    a, b = _fixture(layout), _fixture(layout)
    expected = _observe(reference, a, masked, copy)
    with r.capture_dispatch() as routes, r.accelerate_sigma_clip() as scope:
        actual = _observe(candidate, b, masked, copy)
    assert expected == actual
    assert scope.accepted == backend_count(routes, "stats.SigmaClip", "rust") == 1
    assert scope.declined == 0 and scope.restored
    if layout == "locked" and not copy and masked:
        assert expected[0][0] is ValueError
    else:
        assert expected[0] is None
    assert expected[1] == []


@pytest.mark.parametrize("n", [8, 9, 15, 16, 127, 128, 129, 8191, 8192, 8193, 65537, 100003])
@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("limit", [1, 2, 5, None])
def test_reductions_endpoints_and_reused_object(n, center, scale, limit):
    a = np.random.default_rng(n).normal(size=n)
    a[::43] += 4
    a[::61] = -0.0

    def run():
        clip = SigmaClip(cenfunc=center, stdfunc=scale, maxiters=limit)
        first = clip(a, masked=False, return_bounds=True)
        before = _state(clip)
        for special in [a[:0], np.ma.masked_all(10)]:
            result, low, high = clip(special, return_bounds=True)
            if special.size:
                assert result is special
            assert low is first[1] and high is first[2] and _state(clip) == before
        second = clip(-a, masked=False)
        return snapshot(first[0]), before, snapshot(second), _state(clip)

    reference = run()
    with r.accelerate_sigma_clip() as scope:
        assert run() == reference
    assert scope.accepted == 2


def test_widening_bounds_are_not_intersection_history():
    data = np.array([-21.0, 57, -68, 46, -45, -6, 72, 59, 83, 48, -79, -84])
    clip = SigmaClip(sigma_lower=2, sigma_upper=1, cenfunc="mean", stdfunc="mad_std", maxiters=2)
    expected = clip(data, masked=False), clip(data)
    with r.accelerate_sigma_clip() as scope:
        compact = clip(data, masked=False)
        masked = clip(data)
    assert scope.accepted == 2
    same_array(compact, expected[0])
    assert _storage(masked) == _storage(expected[1])
    assert 83 not in compact and masked.count() == 12 and masked[8] == 83


@pytest.mark.parametrize("limit", [1, 2, None])
@pytest.mark.parametrize("masked", [True, False])
def test_empty_after_first_pass_suppresses_runtime_warnings(limit, masked):
    a = np.array([4.0, 1, 2, 1000, 7, 3, 5, 6, 8])

    def run():
        clip = SigmaClip(sigma=2, cenfunc="mean", stdfunc="mad_std", maxiters=limit)
        return _observe(clip, a.copy(), masked, True)

    reference = run()
    assert reference[:2] == (None, [])
    with r.accelerate_sigma_clip() as scope:
        assert run() == reference
    assert scope.accepted == int(limit == 1) and scope.declined == int(limit != 1)


@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("kind", ["plain", "mask", "mask_value", "combined", "all"])
def test_clipped_statistics_constructor_and_later_reductions(center, scale, kind):
    data = _fixture("flat")
    data[::136] = 19
    mask = np.arange(data.size) % 37 == 0 if kind in ("mask", "combined") else None
    if kind == "all":
        mask = np.ones(data.shape, dtype=bool)
    value = 19 if kind in ("mask_value", "combined") else None

    def run():
        stats = SigmaClippedStats(
            data.copy(), mask=mask, mask_value=value, cenfunc=center, stdfunc=scale
        )
        return (
            stats.axis,
            snapshot(stats.data),
            tuple(
                (type(x), x.tobytes())
                for x in (
                    stats.mean(),
                    stats.median(),
                    stats.mad_std(),
                    stats.std(ddof=1),
                    stats.var(ddof=1),
                    stats.min(),
                    stats.max(),
                    stats.sum(),
                )
            ),
        )

    expected = outcome(run)
    with r.accelerate_sigma_clip() as scope:
        assert outcome(run) == expected
    if kind == "all":
        assert expected[1] == (ValueError, "input data is all masked")
        assert scope.accepted == scope.declined == 0
    else:
        assert expected[1:] == (None, []) and scope.accepted == 1


@pytest.mark.parametrize(
    "reason",
    [
        "nan",
        "infinity",
        "nonfinite_mask",
        "constant",
        "tied",
        "point",
        "large",
        "tiny",
        "float32",
        "int",
        "object",
        "np_limit",
        "negative",
        "float_threshold",
        "callable",
        "metadata",
        "disabled",
        "environment",
        "strict",
        "overridden",
        "subclass",
    ],
)
def test_guarded_dispatch_preserves_errors_warnings_and_state(reason, monkeypatch):
    from contextlib import nullcontext

    data = _fixture("flat")
    clip = SigmaClip
    options = {}
    context = nullcontext()
    if reason == "nan":
        data[1] = np.nan
    if reason == "infinity":
        data[1] = -np.inf
    if reason == "nonfinite_mask":
        data = np.ma.array(data, mask=np.arange(len(data)) == 0)
        data.data[7] = np.inf
    if reason == "constant":
        data[:] = 0
    if reason == "tied":
        data[:] = np.resize([-1.0, 1.0], data.shape)
        options["sigma"] = 1.0
    if reason == "point":
        data = data[:7]
    if reason == "large":
        data[0] = np.nextafter(1e100, np.inf)
    if reason == "tiny":
        data[0] = np.nextafter(1e-100, 0.0)
    if reason in {"float32", "int", "object"}:
        data = data.astype(reason)
    if reason == "np_limit":
        options["maxiters"] = np.int64(3)
    if reason == "negative":
        options["maxiters"] = -1
    if reason == "float_threshold":
        options["sigma"] = np.float32(2.0)
    if reason == "callable":

        def reject(data, axis):
            raise LookupError("custom callback")

        options["cenfunc"] = reject
    if reason == "metadata":
        data = data.astype(np.dtype("f8", metadata={"camera": 5}))
    if reason == "disabled":
        context = r.use_backend("astropy")
    if reason == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    if reason == "strict":
        context = np.errstate(all="raise")
    if reason == "subclass":

        class Shifted(SigmaClip):
            def _compute_bounds(self, data, axis=None):
                super()._compute_bounds(data, axis)
                self._min_value += 0.25

        clip = Shifted

    def observe():
        instance = clip(**options)
        if reason == "overridden":
            instance._compute_bounds = lambda *args, **kwargs: (_ for _ in ()).throw(
                ValueError("own")
            )
        out, error, notices = outcome(lambda: instance(data.copy(), masked=False))
        return error, notices, _state(instance), None if error else snapshot(out)

    with context:
        expected = observe()
        with r.accelerate_sigma_clip() as scope:
            assert observe() == expected
    assert (scope.accepted, scope.declined) == ((1, 0) if reason == "float32" else (0, 1))


def test_scope_lifetime_descriptor_context_and_worker_isolation():
    import rastropy.stats
    from rastropy.stats.sigma_clipping import SigmaClip as Deep

    assert rastropy.stats.SigmaClip is Deep is SigmaClip
    obj = SigmaClip()
    data = _fixture("flat")
    method = obj.__call__
    original = SigmaClip._sigmaclip_noaxis
    expected = _storage(method(data))
    scope = r.accelerate_sigma_clip()
    with ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(RuntimeError, match="main-thread"):
            worker.submit(scope.__enter__).result()
        with pytest.raises(ValueError, match="body"), scope:
            assert _storage(method(data)) == expected
            saved = obj._sigmaclip_noaxis
            assert _storage(Context().run(method, data)) == expected
            assert _storage(worker.submit(copy_context().run, method, data).result()) == expected
            with pytest.raises(ValueError):
                Context().run(scope.__exit__, None, None, None)
            with pytest.raises(RuntimeError, match="nested"), r.accelerate_sigma_clip():
                pass
            assert scope.accepted == 1 and scope.declined == 0
            raise ValueError("body")
    assert SigmaClip._sigmaclip_noaxis is original and scope.restored
    assert _storage(saved(data, masked=True, return_bounds=False, copy=True)) == expected
    assert scope.accepted == 1
    with pytest.raises(RuntimeError, match="reused"), scope:
        pass


def test_original_and_replacement_binding_protection(monkeypatch):
    def foreign(*args, **kwargs):
        raise NotImplementedError

    scope = r.accelerate_sigma_clip()
    original = SigmaClip._sigmaclip_noaxis
    with monkeypatch.context() as patch:
        patch.setattr(SigmaClip, "_sigmaclip_noaxis", foreign)
        with pytest.raises(RuntimeError, match="binding"), scope:
            pass
    try:
        with pytest.raises(RuntimeError, match="overwrite"), scope:
            SigmaClip._sigmaclip_noaxis = foreign
        assert SigmaClip._sigmaclip_noaxis is foreign
    finally:
        SigmaClip._sigmaclip_noaxis = original
    with r.accelerate_sigma_clip() as recovered:
        SigmaClip()(_fixture("flat"))
    assert recovered.restored and recovered.accepted == 1


def test_axis_and_grow_stay_outside_private_wrapper():
    data = _fixture("fortran")

    def run():
        return [
            _storage(SigmaClip(grow=g)(data, axis=a))
            for g, a in ((False, 0), (False, (0, 1)), (1, None))
        ]

    expected = run()
    with r.accelerate_sigma_clip() as scope:
        assert run() == expected
    assert scope.accepted == scope.declined == 0


def test_native_limit_guards_and_borrowed_views():
    args = (2.0, 2.0, 5, False, False, True)
    a = np.arange(24.0)
    # The PyO3 typed-array conversion rejects swapped data before Rust entry.
    with pytest.raises(TypeError, match="values"):
        _native.sigma_clip_state(a.astype(">f8"), *args)
    for data in (a[::2], _fixture("unaligned").ravel()):
        with pytest.raises(ValueError, match="contiguous"):
            _native.sigma_clip_state(data, *args)
    assert _native.sigma_clip_state(a[:7], *args) is None
    assert _native.sigma_clip_state(np.empty(10_000_001), *args) is None
    for lo, hi, count in ((2.0, 2.0, 0), (2.0, 2.0, 1001), (0.0, 2.0, 1), (2.0, np.inf, 1)):
        assert _native.sigma_clip_state(a, lo, hi, count, False, False, True) is None


@pytest.mark.parametrize("name", ["clip_object", "clip_statistics"])
@pytest.mark.parametrize("image", [False, True])
def test_benchmark_gates_and_route(name, image, tmp_path):
    from astropy.io import fits

    from benchmarks.run import _estimate, assert_parity
    from benchmarks.workloads import build

    path = None
    if image:
        path = tmp_path / "pixels.fits"
        fits.writeto(path, _fixture("fortran"))
    case = build(name, "smoke", image_fits=path)
    assert case.rtol == case.atol == case.fixture_metadata["project_votes"] == 0
    assert case.elements == (2048 if image else 2000)
    assert _estimate(name, "smoke", image_fits=path)[0] >= 320
    reference = case.reference()
    with r.capture_dispatch() as dispatch:
        result = case.candidate()
    assert backend_count(dispatch, "stats.SigmaClip", "rust") == 1
    assert_parity(result, reference, 0, 0)
    assert_parity(case.reference(), reference, 0, 0)
    column = "mask" if name == "clip_object" else "survivors"
    result[column].flat[1] = not result[column].flat[1]
    with pytest.raises(AssertionError):
        assert_parity(result, reference, 0, 0)


@pytest.mark.parametrize("n", [8191, 8192, 8193, 15973, 16384, 24577, 65535])
@pytest.mark.parametrize("center,scale", REDUCERS)
@pytest.mark.parametrize("masked", [True, False])
def test_swapped_numpy_buffer_reductions(n, center, scale, masked):
    a = np.random.default_rng(n + 11).lognormal(5, 2, n).astype(">f8")
    options = dict(cenfunc=center, stdfunc=scale, sigma_lower=1.6, sigma_upper=2.4)

    def run():
        return _observe(SigmaClip(**options), a.copy(), masked, True)

    expected = run()
    with r.accelerate_sigma_clip() as scope:
        assert run() == expected
    assert scope.accepted == 1


def test_swapped_second_pass_counterexample():
    # A byte-swapped array is summed in conversion blocks. The native tree
    # and blocked tree agree on pass one and differ after compaction.
    a = np.random.default_rng(4).lognormal(5, 2, 16384).astype(">f8")
    options = dict(sigma_lower=0.4478307514366498, sigma_upper=1.0425912568136992, maxiters=2)
    expected = SigmaClip(**options)(a, return_bounds=True)
    ordinary = SigmaClip(**options)(a.astype("f8"), return_bounds=True)
    assert ordinary[1:] != expected[1:]
    with r.accelerate_sigma_clip() as scope:
        actual = SigmaClip(**options)(a, return_bounds=True)
    assert scope.accepted == 1
    assert _storage(actual[0]) == _storage(expected[0])
    assert np.asarray(actual[1:]).tobytes() == np.asarray(expected[1:]).tobytes()
