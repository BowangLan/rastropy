"""Independent ordered reductions and fresh per-model grids at the native boundary."""

import math
import platform

import numpy as np
import pytest

from rastropy import _native as native

pytestmark = pytest.mark.skipif(
    not native.short_stack_fp_supported(), reason="requires the supported FP environment"
)


def reference(p, w, q, diag):
    # Keep each rounded binary64 operation explicit. NumPy vector log/exp
    # routines can have different rounding from the scalar SciPy inner loop.
    norm = (1.0 / math.tau) / diag[0] / diag[1]
    rows = list(zip(p.tolist(), w.tolist(), strict=True))
    expected = []
    for a, b in q.tolist():
        total = 0.0
        for (x, y), weight in rows:
            dx, dy = x - a, y - b
            r2 = dx * dx + dy * dy
            total += weight * (math.exp(-r2 / 2.0) * norm)
        expected.append(total)
    return np.array(expected)


def test_dispatch_profile():
    pool = native.LensWorkers(1)
    width = pool.density_lanes
    assert width in (1, 4, 8)
    if width > 1:
        assert platform.libc_ver() in (("glibc", "2.39"), ("glibc", "2.43"))
    with pytest.raises(AttributeError):
        pool.density_lanes = 8
    assert native.LensWorkers(8).density_lanes == width


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 7, 8, 9, 13, 17, 32, 49, 101, 1024])
@pytest.mark.parametrize("workers", [1, 3, 8])
def test_order_and_partial_chunks(n, workers):
    rng = np.random.default_rng(82000 + n)
    p = rng.normal(size=(257, 2)) * 3
    w = rng.random(len(p))
    q = rng.normal(size=(n, 2)) * 2
    w[::5] = 0
    # Adding the largest term in a different order rounds differently.
    w[1:45] *= 2.0**-53
    diag = [0.036, 2.817e7]
    frozen = [x.tobytes() for x in (p, w, q)]
    expected = reference(p, w, q, diag)
    actual = native.ensemble_density(p, w, q, diag, native.LensWorkers(workers))
    assert actual.shape == (n,) and actual.flags.writeable
    assert actual.tobytes() == expected.tobytes()
    assert [x.tobytes() for x in (p, w, q)] == frozen


@pytest.mark.parametrize("workers", [1, 2, 5])
def test_exponential_rounding_edges(workers):
    # One live sample gives direct visibility into exponential rounding.
    # The other points have zero weight and still participate in each sum.
    p = np.zeros((128, 2))
    w = np.zeros(128)
    w[0] = 1
    diag = [0.125, 0.25]
    edges = np.sqrt(2.0 * (np.arange(1024) + 0.5) * (math.log(2.0) / 128))
    values = np.r_[
        0.0,
        -0.0,
        2.0**-26.5,
        2.0**-100,
        2.0**-520,
        2.0**-537,
        np.nextafter(32.0, 0.0),
        32.0,
        np.nextafter(32.0, np.inf),
        37.0,
        np.nextafter(edges, 0.0),
        edges,
        np.nextafter(edges, np.inf),
    ]
    worker = native.LensWorkers(workers)
    for x in np.array_split(values, 5):
        q = np.column_stack((x, np.zeros(len(x))))
        actual = native.ensemble_density(p, w, q, diag, worker)
        assert actual.tobytes() == reference(p, w, q, diag).tobytes()


def test_all_exponential_table_transitions():
    # Bracket every half-integer reduction threshold for -512 < x <= 0.
    # The multiply used to check the bracket rounds once, so strict
    # inequalities also put the exact product on the corresponding side.
    step = float.fromhex("0x1.71547652b82fep+7")
    thresholds = np.arange(round(512 * step)) + 0.5
    assert len(thresholds) == 94548
    radii = np.sqrt(2 * thresholds / step)
    lo, hi = np.nextafter(radii, 0), np.nextafter(radii, np.inf)
    below, above = np.nextafter(lo, 0), np.nextafter(hi, np.inf)
    assert np.all(below * below / 2 * step < thresholds)
    assert np.all(above * above / 2 * step > thresholds)
    # An exactly unit normalization and a single nonzero weight make the
    # returned density the actual exponential, including its last bit.
    p = np.zeros((128, 2))
    w = np.zeros(128)
    w[0] = 1
    pool = native.LensWorkers(1)
    values = np.stack((below, lo, radii, hi, above), axis=1).ravel()
    for start in range(0, len(values), 1024):
        x = values[start : start + 1024]
        q = np.column_stack((x, np.zeros(len(x))))
        expected = np.array([math.exp(-(v * v) / 2) for v in x.tolist()])
        actual = native.ensemble_density(p, w, q, [1 / math.tau, 1.0], pool)
        assert actual.tobytes() == expected.tobytes()


@pytest.mark.parametrize("distance", [38.0, 39.0, 1e60, np.inf, np.nan])
def test_any_bad_density_declines_the_batch(distance):
    p = np.zeros((128, 2))
    w = np.full(128, 1 / 128)
    q = np.zeros((37, 2))
    q[-1, 1] = distance
    assert native.ensemble_density(p, w, q, [1.0, 1.0], native.LensWorkers(3)) is None


@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize(
    "count,stop", [(16, 4.0), (17, 1.01), (100, 3.0), (101, 12.0), (4095, 2.02)]
)
def test_grids_match_individual_integrals(fixed, count, stop):
    z = np.linspace(0.0, stop, count + 1)
    lenses = np.array([[0.1, 0.2, 0.1], [z[4], stop, 0.1]])
    matter = np.full(9, 0.3) if fixed else np.array([0.0, 1.0, 0.01, 0.1, 0.3, 0.5, 0.7, 0.99, 1.0])
    params = np.column_stack((np.linspace(1.0, 200.0, len(matter)), matter))
    pool = native.LensWorkers(3)
    for i in range(2):
        out = native.ensemble_grids(z, params, lenses, pool)
        assert out is not None
        rows = out.reshape(len(matter), -1)
        for row, (h0, om) in zip(rows, params.tolist(), strict=True):
            y = native.flat_distance_grid(z, om, 1.0 - om, (299792458.0 / h0) * 0.001)
            assert row[: len(z)].tobytes() == y.tobytes()
            for j, (zd, zs, pivot) in enumerate(lenses):
                prediction = native.lens_predictions(z, y, zd, zs, pivot)
                start = len(z) + 4 * j
                assert row[start : start + 4].tobytes() == np.asarray(prediction).tobytes()
        # No cross-call reuse of a live grid or the last common matter value.
        if count != 16:
            z[2] = np.nextafter(z[2], np.inf)
        params[-1, 1] = np.nextafter(0.3, 1.0)


def test_invalid_later_proposal_or_grid():
    params = np.tile([72.0, 0.3], (33, 1))
    z = np.linspace(0.0, 2.0, 33)
    lenses = np.array([[0.1, 0.8, 0.1]])
    worker = native.LensWorkers(8)
    for x in (np.nan, -1.0, 1.000001):
        params[-1, 1] = x
        assert native.ensemble_grids(z, params, lenses, worker) is None
    params[-1, 1] = 0.3
    for x in (np.nan, 0.0, z[-2], z[-2] + 0.250001):
        z[-1] = x
        assert native.ensemble_grids(z, params, lenses, worker) is None
