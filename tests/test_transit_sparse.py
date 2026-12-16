"""Differential BLS tests for sparse windows and the dense rejection rule."""

import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as r
from rastropy import _native


def compare(args, likelihood):
    original = methods.bls_impl
    inputs = [a.tobytes() for a in args[:5]]
    expected = original(*args, likelihood)
    with r.accelerate_transit_search(workers=1) as scope:
        actual = methods.bls_impl(*args, likelihood)
    assert scope.restored and (scope.accepted, scope.declined) == (1, 0)
    assert original is methods.bls_impl
    assert inputs == [a.tobytes() for a in args[:5]]
    for a, b in zip(actual, expected, strict=True):
        assert type(a) is type(b) is np.ndarray
        assert (a.shape, a.strides, a.dtype, a.flags.num) == (
            b.shape,
            b.strides,
            b.dtype,
            b.flags.num,
        )
        assert a.tobytes() == b.tobytes()
        assert all(a is c or not np.shares_memory(a, c) for c in actual)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("pad", [1, 2, 7, 32, 64])
@pytest.mark.parametrize("kind", ["zero", "repeated", "clustered", "irregular"])
def test_mixed_grids_and_ties(likelihood, pad, kind):
    # A single period call alternates between both sides of 8 bins per
    # sample. Reused scratch must not carry state between these periods.
    n = 64
    rng = np.random.default_rng(517)
    t = rng.uniform(0, 110, n)
    y = rng.standard_normal(n)
    w = rng.uniform(0.5, 3, n)
    period = 8 * n / 64
    if kind == "zero":
        y.fill(-0.0)
    elif kind == "repeated":
        t = np.resize([0.0, period, period - 1 / 64, 1 / 64, 6.0, 6.0, 4.0], n)
        y = np.resize([-1.0, 1.0, 1.0, -1.0], n)
        w.fill(1)
    elif kind == "clustered":
        t = np.resize([0.0, 0.0, 0.0, 0.5, 1.0, 1.0, 5.0, 17.0], n)
        y = np.resize([1e25, -1e25, 0.1, -0.1, 0.2], n)
    t[-1] = 0.0
    periods = np.array(
        [
            period,
            8.0,
            np.nextafter(period, 0.0),
            period - 1 / 64,
            period * 3,
            np.nextafter(period, 50.0),
            5.0,
            period,
            200.0,
        ]
    )
    durations = np.array([pad, pad + 1, pad * 3, pad]) / 64
    compare((t, y, w, periods, durations, pad), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("amp", [1e-178, 1e-53, 1e-49, 1e-8, 1.0, 1e27])
@pytest.mark.parametrize("constant", [-50.0, 0.0, 50.0])
def test_cancellation_and_thresholds(likelihood, amp, constant):
    rng = np.random.default_rng(41)
    t = np.arange(123) / 16.0
    y = (constant + rng.normal(size=len(t))) * amp
    w = rng.uniform(0.125, 4000.0, len(t))
    periods = np.r_[np.linspace(0.75, 2.25, 32), 48.0, 55.0]
    widths = np.array([0.0625, 0.25, 0.125, 0.5])
    compare((t, y, w, periods, widths, 8), likelihood)


def test_sparse_last_bin_limit_and_whole_request_decline():
    t = np.arange(32) / 1024.0
    y = np.sin(t)
    w = np.ones_like(y)
    d = np.array([1 / 1024.0])
    periods = np.full(8, 1e6 * d[0])
    values = _native.bls_likelihood(t, y, w, periods, d, 1)
    assert values is not None
    periods[-1] = np.nextafter(periods[-1], np.inf)
    assert _native.bls_likelihood(t, y, w, periods, d, 1) is None
    periods.fill(5.0)
    periods[0] = 0.5
    # No valid window in the first period. Its C output has unspecified
    # slots, so assert delegation and restoration without reading those.
    assert _native.bls_likelihood(np.zeros_like(t), y, w, periods, d, 1) is None
    with r.accelerate_transit_search() as scope:
        methods.bls_impl(np.zeros_like(t), y, w, periods, d, 1, True)
    assert (scope.accepted, scope.declined, scope.restored) == (0, 1, True)


def test_original_times_results_mutation_and_failure():
    t = Time(55425 + np.arange(43) ** 1.31, format="mjd", scale="tdb")
    y = np.cos(np.arange(43)) * u.mJy
    model = BoxLeastSquares(t, y, 0.5 * u.mJy)
    p = np.linspace(2, 17, 80) * u.day
    d = [5, 15, 90] * u.minute
    search = model.power

    def state():
        result = search(p, d, objective="snr")
        k = result.power.argmax()
        args = (result.period[k], result.duration[k], result.transit_time[k])
        products = model.model(t, *args), model.transit_mask(t, *args)
        when = result.transit_time
        fields = [
            when.jd1,
            when.jd2,
            *(v for k, v in result.items() if k not in ("transit_time", "objective")),
            *products,
        ]
        saved = [
            (
                type(a),
                a.shape,
                a.strides,
                a.dtype,
                getattr(a, "unit", None),
                np.asarray(a).tobytes(),
            )
            for a in fields
        ]
        result.power[0] = -1
        return (tuple(result), result.objective, when.scale, when.format, saved)

    with warnings.catch_warnings(record=True) as stock:
        expected = state()
    with pytest.raises(ValueError) as ref:
        search(p, [3] * u.day)
    with r.accelerate_transit_search() as scope, warnings.catch_warnings(record=True) as trial:
        for _ in range(2):
            assert state() == expected
        with pytest.raises(ValueError) as err:
            search(p, [3] * u.day)
    assert ref.value.args == err.value.args
    assert not stock and not trial
    assert (scope.accepted, scope.declined, scope.restored) == (2, 0, True)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("seed", range(16))
def test_sorted_durations_and_repeated_prefix_pairs(likelihood, seed):
    rng = np.random.default_rng(seed)
    n = 48 + seed
    t = rng.choice(400, n) / 32
    t[:3] = [0.0, 1 / 256, 3 / 256]
    y = rng.choice([-1.0, 0.0, 1.0], n)
    w = rng.choice([0.5, 1.0, 2.0], n)
    if seed % 4 == 0:
        # Equal scores from windows at different starts and durations.
        y.fill(0.0)
        y[0] = y[n // 2] = -1.0
        w.fill(1.0)
    if seed % 4 == 1:
        # Trigger the work budget for a dense cluster on a sparse grid.
        t = np.arange(n) / 256
    periods = np.r_[10.0, 7.5, 2.0, 10.0, np.nextafter(8.0, 7.0), 20.0, 14.0, 9.0]
    ds = np.array([1.0, 3.0, 3.0, 7.0, 12.0, 21.0, 24.0, 32.0]) / 32
    compare((t, y, w, periods, ds, 8), likelihood)


def test_sparse_sorted_tie_prefers_earlier_duration():
    # One wide dip earlier in phase and an equally deep compact dip later.
    # The first equal-width match must beat the earlier phase.
    t = np.r_[0.0, 0.125, 0.375, 1.0, 1.0, np.arange(27) / 16 + 3]
    y = np.zeros_like(t)
    y[1:5] = -1.0
    p = np.arange(10.0, 18.0)
    args = (t, y, np.ones_like(t), p, np.array([1 / 32, 1 / 2]), 8)
    compare(args, True)
    result = _native.bls_likelihood(*args, True)
    np.testing.assert_array_equal(result[3], np.full_like(p, 1 / 32))
    np.testing.assert_array_equal(result[4], np.full_like(p, 1 - 3 / 256))


def test_absolute_durations_and_unsupported_numpy(monkeypatch):
    t = np.linspace(0.0, 1100.0, 88)
    model = BoxLeastSquares(t, np.sin(t))
    p = np.linspace(1.0, 10.0, 32)
    d = np.array([5.0, 15.0, 80.0]) / 1440
    expected = model.power(p, d)
    original = methods.bls_impl
    with r.accelerate_transit_search() as scope:
        actual = model.power(p, -d)
        monkeypatch.setattr(np, "__version__", "0.0")
        delegated = model.power(p, -d)
    for answer in actual, delegated:
        assert tuple(answer) == tuple(expected)
        for key in expected:
            if key == "objective":
                assert expected[key] == answer[key]
            else:
                assert np.asarray(expected[key]).tobytes() == np.asarray(answer[key]).tobytes()
    assert methods.bls_impl is original
    assert (scope.accepted, scope.declined, scope.restored) == (1, 1, True)


def test_sparse_interleaved_workers():
    # Above the million-pair worker threshold. The actual count is also
    # limited by affinity and memory. Compare the serial and threaded results.
    t = np.arange(256) * 1.125
    p = np.resize(np.array([11.0, 21.0, 10.0, 11.0, 15.0, 18.0, 27.0]), 4000)
    d = np.array([1.0, 4.0, 8.0]) / 100.0
    args = (t, np.sin(t), np.linspace(0.25, 1.0, len(t)), p, d, 10, False)
    serial = _native.bls_likelihood(*args, 1)
    parallel, workers = _native.bls_likelihood(*args, 3, True)
    assert 1 <= workers <= 3
    for a, b in zip(serial, parallel, strict=True):
        assert a.tobytes() == b.tobytes()


def mixed_grid(case, ratio=32):
    rng = np.random.default_rng([20261221, case])
    n = int(rng.integers(32, 113))
    pad = (1, 2, 7, 10, 31, 64)[case % 6]
    step = 2.0 ** int(rng.integers(-19, 1))
    transition = ratio * n
    # Test both the new cutoff and the original set of 32:1 probes.
    # At 8:1, ceil(g-1) is dense and its next float is sparse.
    periods = step * np.array(
        [
            transition - 1,
            np.nextafter(transition - 1, np.inf),
            transition,
            transition - 2,
            transition + 1,
            transition,
            transition * 2,
            transition - 1,
        ]
    )
    # Probe half-bin rounding from both sides, with and without reordering.
    width = np.sort(rng.integers(pad, transition - 3, size=1 + case % 32)) + 0.5
    width[0] = pad
    if len(width) > 2:
        width[1] = np.nextafter(pad + 0.5, -np.inf)
        width[2] = np.nextafter(pad + 0.5, np.inf)
    if (case // 32) % 2:
        rng.shuffle(width)
    t = rng.uniform(0, transition * 64.0, n)
    if (case // 17) % 2:
        t = np.rint(t) % transition
    t[:7] = [0, 0, transition - 1, transition, transition + 1, pad, pad]
    rng.shuffle(t)
    scale = (-1074, -540, -178, -168, 0, 98)[(case // 6) % 6]
    y = np.ldexp(rng.uniform(-1, 1, n), scale)
    w = 2.0 ** rng.uniform(-66, 99, n)
    if case % 7 == 0:
        y[:] = rng.choice([-1.0, 0.0, 1.0], n)
    if case % 5 == 0:
        w.fill(1.0)
    if case % 11 == 0:
        w[:] = rng.choice([1e-20, np.finfo(float).eps, 1e30], n)
    args = (t * step, y, w, periods, width * step, pad)
    for i, arr in enumerate(args[:5]):
        if (case >> (i + 2)) & 1:
            arr.flags.writeable = False
    return args


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("ratio", [8, 32])
def test_read_only_inputs_across_sparse_cutoff(likelihood, ratio):
    # Astropy initializes the objective to -inf. When a period has no
    # valid window, other output slots can be unspecified. Inspect the
    # objective alone in that case and require whole-call delegation.
    original = methods.bls_impl
    with r.accelerate_transit_search(workers=1) as scope:
        for case in range(1024):
            args = mixed_grid(case, ratio)
            before = [(v.flags.num, v.tobytes()) for v in args[:5]]
            accepted, declined = scope.accepted, scope.declined
            ref = original(*args, likelihood)
            got = methods.bls_impl(*args, likelihood)
            assert before == [(v.flags.num, v.tobytes()) for v in args[:5]], case
            assert len(ref) == len(got) == 7
            if np.isneginf(ref[0]).any():
                assert (scope.accepted, scope.declined) == (accepted, declined + 1), case
                assert ref[0].tobytes() == got[0].tobytes()
            else:
                assert (scope.accepted, scope.declined) == (accepted + 1, declined), case
                for i, (a, b) in enumerate(zip(ref, got, strict=True)):
                    assert type(a) is type(b) is np.ndarray
                    assert a.base is b.base is None
                    assert (a.shape, a.strides, a.flags.num, a.dtype) == (
                        b.shape,
                        b.strides,
                        b.flags.num,
                        b.dtype,
                    )
                    assert a.tobytes() == b.tobytes(), (case, i)
    assert scope.accepted and scope.declined
    assert scope.restored and methods.bls_impl is original


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("tail", range(8))
@pytest.mark.parametrize("kind", ["dense", "sparse", "both"])
def test_block_collisions_and_reuse(likelihood, tail, kind):
    """Cancellations cross both 4- and 8-sample boundaries, then hit the tail."""
    n = 80 + tail
    rng = np.random.default_rng(278 + tail)
    t = np.resize([0.25, 0.0, 0.0, 0.25, 0.25, 0.0, 0.0, 0.25], n)
    t[20:65] = rng.integers(0, 112, 45) / 64
    y = np.resize([1.0, -1e19, 1e19, -1e20, 1e20, -3.0, 0.125, -2.0], n)
    w = np.ones(n)
    y[20:65] = rng.normal(size=45)
    w[20:65] = rng.uniform(0.25, 4, 45)
    dense = np.linspace(2, 9, 8)
    sparse = np.linspace(48, 100, 8)
    periods = {"dense": dense, "sparse": sparse, "both": np.c_[sparse, dense].ravel()}[kind]
    for a in (t, y, w):
        a.flags.writeable = False
    compare((t, y, w, periods, np.array([1, 3, 3, 5, 7, 25]) / 64, 1), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("exponent", [-550, -169, -166, -165, -117, -23, 0, 25, 95])
@pytest.mark.parametrize("condition", ["mean", "alternating", "outlier"])
def test_sorted_sparse_screen_at_score_boundaries(likelihood, exponent, condition):
    # All widths stay in order, including rounded ties. The single-sample
    # windows compete with each other and with repeated two-sample dips.
    rng = np.random.default_rng(6189)
    t = np.arange(96, dtype=float) * 0.125
    t[1::2] = t[::2] + np.resize([1, 2, 4, 8, 16], 48) / 256
    y = rng.uniform(-1, 1, len(t))
    w = np.ones(len(t))
    if condition == "mean":
        y = 1.0 + np.ldexp(y, -42)
    elif condition == "alternating":
        y[::2] = -1
        y[1::2] = np.nextafter(1.0, 0.0)
        w[2::7] = 1e-14
    else:
        y[-2:] = -1.25
        w[-2] = 1e14
    y = np.ldexp(y, exponent)
    d = np.array([1, 1, 1.25, 2.5, 4, 8, 17, 18, 19], dtype=float) / 256
    periods = np.linspace(13, 16, 9)
    compare((t, y, w, periods, d, 1), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
def test_abandoned_sparse_search_discards_the_incumbent(likelihood):
    # Hundreds of nearby observations force the bounded pair traversal to
    # give up after it has seen a high score. The true dip occurs later.
    t = np.arange(400, dtype=float) / 4096
    y = np.ones_like(t)
    y[1:7] = -1.0
    y[-36:] = -2.0
    p = np.linspace(4, 5, 8)
    compare((t, y, np.ones_like(t), p, np.array([1, 100, 160]) / 4096, 1), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("oversample", [1, 7, 64])
@pytest.mark.parametrize("tail", range(8))
def test_reuse_after_changing_grid_and_padding(likelihood, oversample, tail):
    n = 64 + tail
    rng = np.random.default_rng(2_830_000 + n)
    # Either side of a word, page and map boundary, with repeated visits.
    t = np.resize([0, 1, 62, 63, 64, 65, 4094, 4095, 4096, 8191, 32767, 32768], n).astype(float)
    t[32:] = rng.uniform(0, 65536, n - 32)
    y = rng.normal(size=n)
    y[:24] = np.resize([1e16, -1e16, 0.25, -0.5], 24)
    w = rng.uniform(0.125, 2.0, n)
    p = np.array([8 * n - 1, 4095, 32768, 32769, 8 * n, 128, 65536, 4096, 8 * n - 1, 4097], float)
    durations = np.array([oversample, 65, 76, 80, 99], float)
    for order in ([0, 1, 2, 3, 4], [4, 1, 0, 2, 3]):
        compare((t, y, w, p, durations[order], oversample), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("lane", range(16))
def test_first_peak_in_every_mask_position(likelihood, lane):
    # Consecutive one-bin dips set equal maxima. Reversing the middle
    # two lanes of a SIMD group would choose a later transit.
    t = np.arange(96, dtype=np.float64)
    y = np.ones_like(t)
    y[lane : lane + 2] = -1
    periods = np.arange(112, 128, dtype=np.float64)
    args = t, y, np.ones_like(t), periods, np.array([1.0]), 1
    compare(args, likelihood)
    fields = _native.bls_likelihood(*args, likelihood)
    np.testing.assert_array_equal(fields[4], np.full_like(periods, lane + 0.5))


@pytest.mark.parametrize("likelihood", [True, False])
@pytest.mark.parametrize("step", [1e-6, 1.0 / 2880, 0.005, 1.25])
def test_cycle_and_phase_boundaries(likelihood, step):
    periods = np.array([127, 256, 513, 1023, 1024, 4096, 32768, 32769], float) * step
    times = [0.0, 1e7, np.nextafter(0.0, 1.0), -0.0]
    for p in periods:
        for cycle in (1, 13, int(1e7 / p) - 1):
            for k in (0, 1, 3, 40):
                x = p * cycle + k * step
                times.extend([np.nextafter(x, 0), x, np.nextafter(x, np.inf)])
    t = np.array(times)
    rng = np.random.default_rng(991)
    y = rng.normal(size=len(t))
    weights = rng.uniform(0.25, 2.0, len(t))
    d = step * np.array([1.0, 10.0, 22.0])
    compare((t, y, weights, periods, d, 1), likelihood)


@pytest.mark.parametrize("likelihood", [True, False])
def test_one_weight_ulp_reverses_the_phase_at_wrap(likelihood):
    # A window at zero and one crossing the boundary include rows 0 and 1.
    # The second obtains their sum by subtracting two larger prefixes.
    # Never deduplicate these scores by membership or use approximate ties.
    rows = np.arange(32, dtype="f8")
    t = rows * 4
    t[1] = 1
    y = (rows % 7 - 3) / 37
    y[:2] = [-1, -0.75]
    weights = (rows % 11 + 1) / 13
    # Alternate dense, bitmap and sorted sparse paths in a single call.
    periods = np.array([202.0, 511.0, 65535.0, 128.0, 256.0, 32768.0, 32769.0, 202.0])
    for weight, expected in [
        (26 / 121, periods - 1.0),
        (np.nextafter(26 / 121, np.inf), np.full_like(periods, 2.0)),
    ]:
        weights[0] = weight
        args = t, y, weights, periods, np.array([4.0]), 4
        reference = methods.bls_impl(*args, likelihood)
        np.testing.assert_array_equal(reference[4], expected)
        compare(args, likelihood)
