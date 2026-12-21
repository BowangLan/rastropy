"""Histories of unequal length, invisible future data and exact visit decisions."""

import itertools
import math
import struct

import numpy as np
import pytest
from astropy.stats import bayesian_blocks

import rastropy as rt
from examples import wise_history as original
from examples import wise_prefixes as app
from examples.infrared_search import Visits
from rastropy.stats import bayesian_blocks as direct


def sample(sizes=(0, 1, 2, 3, 6, 7, 12, 64, 0, 1), seed=12):
    rng = np.random.default_rng(seed)
    n = sum(sizes)
    dates = np.concatenate([np.arange(m, dtype=np.float64) for m in sizes])
    # Interleave duplicate fluxes, ties, and a wide range of errors.
    y = rng.choice([1e-12, 0.3, 1.0, 2.0, 1e12], size=(2, n))
    s = rng.choice([1e-12, 0.025, 1.0, 1e12], size=(2, n))
    return Visits(
        np.arange(len(sizes), dtype=np.int64)[::-1],
        np.cumsum([0, *sizes], dtype=np.int64),
        dates + 55000,
        y,
        s,
        np.full(n, 3, dtype=np.int64),
    )


def segmented(v, choices):
    histories = original.fit(v, None)
    for k, (h, (first, second)) in enumerate(zip(histories, choices, strict=True)):
        t = v.times[h.start : h.stop]

        def edges(mask):
            limits = np.array([x for j, x in enumerate((t[:-1] + t[1:]) / 2) if mask & (1 << j)])
            return np.r_[t[0], limits, t[-1]]

        histories[k] = h._replace(edges=(edges(first), edges(second)))
    return histories


def bits(arrays):
    return [
        (type(x), x.dtype.str, x.shape, x.strides, x.flags.writeable, x.tobytes()) for x in arrays
    ]


def snapshot(v, fits):
    return bits([*v, *(x for h in fits for x in h.edges)])


def observe(result):
    states, decisions = result
    return [
        (struct.pack("!ddd", *base[:3]), bits([base.high])) for pair in states for base in pair
    ], [(tuple(row), row.alert) for row in decisions]


def check(v, histories):
    before = snapshot(v, histories)
    expected = observe(original.compare(v, histories))
    states, updates = app.compare(v, iter(histories))
    assert observe((states, updates)) == expected
    masks = [b.high for pair in states for b in pair]
    assert all(x.flags.owndata and x.flags.writeable for x in masks)
    assert len({id(x) for x in masks}) == 2 * len(histories)
    assert all(type(flag) is bool for u in updates for flag in u[3:])
    assert snapshot(v, histories) == before
    return states, updates


@pytest.mark.parametrize("n", [0, 1, 2])
def test_empty_prefix_sets(n):
    v = sample((n, 0, 0, n))
    assert check(v, []) == ([], [])


@pytest.mark.parametrize("width", [1, 2, 3, 7, 61, 62, 63, 64, 2048])
def test_gather_is_ordered_and_excludes_current_visit(monkeypatch, width):
    monkeypatch.setattr(app.batch, "CHUNK", width)
    v = sample()
    rng = np.random.default_rng(672)
    choices = rng.integers(0, 2**62, size=(sum(max(0, int(n) - 2) for n in np.diff(v.offsets)), 2))
    fits = segmented(v, choices)
    for item in [*v, *(x for h in fits for x in h.edges)]:
        item.flags.writeable = False
    for tile in app._chunks(v, fits):
        assert 1 <= len(tile) <= width
        packed = app._gather(v, tile)
        for k, (i, a, j, _) in enumerate(tile):
            assert packed.parents[k] == v.parents[i]
            lo, hi = packed.offsets[k : k + 2]
            for actual, source in zip(packed[2:], v[2:], strict=True):
                assert actual[..., lo:hi].tobytes() == source[..., a:j].tobytes()
    check(v, fits)


def test_every_pair_of_partitions_of_seven_earlier_visits_across_default_tile():
    # 64 ways to partition each band. Include the shorter prefixes as well.
    v = sample((8,) * (64 * 64))
    pairs = itertools.product(range(64), repeat=2)
    histories = segmented(v, (p for p in pairs for _ in range(6)))
    states, updates = check(v, histories)
    assert len(updates) == len(states) == 6 * 4096


def test_strict_five_sigma_and_adjacent_binary64_values():
    v = sample((3, 3, 3))
    v.flux[:] = 2.0
    v.errors[:] = 1.0
    v.errors[:, 2::3] = math.sqrt(0.5)
    cutoff = 2 + 5 * math.hypot(math.sqrt(2) / 2, v.errors[1, 2])
    v.flux[:, 2::3] = [np.nextafter(cutoff, -np.inf), cutoff, np.nextafter(cutoff, np.inf)]
    _, out = check(v, original.fit(v, None))
    assert [x.alert for x in out] == [False, False, True]


def test_change_future_observations_in_one_tile_only():
    v = sample((15, 10))
    v.flux[:] = np.arange(1, 26, dtype=np.float64)
    v.errors[:] = 1
    old, before = check(v, original.fit(v))
    v.flux[:, 5:15] *= 100
    new, after = check(v, original.fit(v))
    assert observe((old[:4], before[:3])) == observe((new[:4], after[:3]))
    assert before[3].alert is False and after[3].alert is True
    assert observe((old[13:], before[13:])) == observe((new[13:], after[13:]))


@pytest.mark.parametrize(
    "kind", ["missing", "surplus", "order", "source", "stop", "band", "end", "empty", "nan"]
)
def test_misplaced_or_invalid_histories_fail_closed(kind):
    v = sample((6, 5))
    fits = original.fit(v, None)
    if kind == "missing":
        fits.pop()
    elif kind == "surplus":
        fits.append(fits[0])
    elif kind == "order":
        fits.reverse()
    elif kind == "source":
        fits[0] = fits[0]._replace(source=1)
    elif kind == "stop":
        fits[1] = fits[1]._replace(stop=4)
    elif kind == "band":
        fits[0] = fits[0]._replace(edges=fits[0].edges[:1])
    elif kind == "end":
        fits[0].edges[0][-1] = v.times[2]
    else:
        a, b = fits[0].edges
        fits[0] = fits[0]._replace(edges=(np.insert(a, 1, a[0] if kind == "empty" else np.nan), b))
    before = snapshot(v, fits)
    with pytest.raises(ValueError):
        app.compare(v, fits)
    assert snapshot(v, fits) == before


@pytest.mark.parametrize(
    "kind", ["long", "bright", "tiny", "nonfinite", "stride", "masked", "counts", "time", "offsets"]
)
def test_invalid_observations_cannot_fit_or_publish(kind, tmp_path):
    v = sample((65 if kind == "long" else 8,))
    if kind == "bright":
        v.flux[-1, 3] = np.nextafter(1e12, np.inf)
    elif kind == "tiny":
        v.errors[0, 4] = np.nextafter(1e-12, 0)
    elif kind == "nonfinite":
        v.errors[1, 0] = np.nan
    elif kind == "stride":
        v = v._replace(flux=v.flux[:, ::-1])
    elif kind == "masked":
        v = v._replace(times=np.ma.asarray(v.times))
    elif kind == "counts":
        v.counts[-1] = 2
    elif kind == "time":
        v.times[-1] = v.times[-2]
    elif kind == "offsets":
        v.offsets[-1] -= 1
    path = tmp_path / "unwritten.csv"
    with pytest.raises(ValueError):
        app.run(v, path, lambda *a, **kw: pytest.fail("unexpected solver"))
    assert not path.exists()


@pytest.mark.parametrize("solver", [bayesian_blocks, direct, None])
def test_output_bytes_and_no_overwrite(solver, tmp_path):
    v = sample((8, 0, 2, 3, 9))
    v.flux[:] = np.tile([1.0, 5.0, 10.0, 1.0, 2.0, 1.0, 1.0, 1.0, 20.0, 1.0, 4.0], 2)
    v.errors[:] = 0.1
    first, second = tmp_path / "oracle.csv", tmp_path / "test.csv"
    expected = original.run(v, first, None if solver is None else bayesian_blocks)
    with rt.capture_dispatch(details=True) as seen:
        assert app.run(v, second, solver) == expected
    if solver is direct:
        assert dict(seen) == {("stats.bayesian_blocks", "rust", "measures"): 2 * expected[0]}
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(FileExistsError):
        app.run(v, second, solver)
    assert second.read_bytes() == first.read_bytes()
