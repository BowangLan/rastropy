"""Whole scalar searches and their proposed batched statistics."""

import warnings
from contextlib import nullcontext

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("gammapy")
from test_gammapy_sensitivity import array, example, state  # noqa: E402

from rastropy import _gammapy_grid as grid  # noqa: E402
from rastropy import _gammapy_sensitivity as a  # noqa: E402

GRID = a._OP, "rust", "grid"
SCALAR = a._OP, "rust", "normalization"
REF = a._OP, "gammapy", "reference"


@pytest.mark.parametrize("n,m", [(1, 1), (2, 7), (3, 9), (4, 128), (2, 129), (1, 1024)])
def test_statistics_and_significance_bitwise(n, m):
    rng = np.random.default_rng(n * 100 + m)
    shape = m, 1, 1
    t = rng.uniform(0.0, 5.0, size=n * m)
    t[:3] = -0.0
    inputs = []
    for i in range(n):
        off = rng.integers(0, 120, size=shape).astype((">i4", "f8", ">f4", "u2")[i])
        off[0] = 0
        alpha = rng.uniform(1e-4, 0.75, size=shape)
        mask = rng.random(shape) > 0.25
        if i == 2:
            mask[:] = False
        inputs.append((off, alpha, mask))
    back = np.stack([off * alpha for off, alpha, _ in inputs]).ravel()
    anchors = rng.uniform(0.1, 5, size=n)
    plan = t, back, anchors, inputs, np.zeros(shape)
    x = np.geomspace(1e-300, 100, 101)
    expected = np.asarray([a._statistic(plan, float(v)) for v in x])
    saved = [array(t), array(back), array(anchors), array(x)]
    actual = grid.statistics(plan, x)
    assert array(expected) == array(actual)
    assert array(grid._SIGMA(actual)) == array(np.array([grid._SIGMA(z) for z in expected]))
    assert saved == [array(t), array(back), array(anchors), array(x)]
    x[-1] = anchors[-1]
    assert grid.statistics(plan, x) is None


@pytest.mark.parametrize("slot", range(4))
@pytest.mark.parametrize("case", ["unaligned", "strided", "empty", "nan", "inf"])
def test_raw_buffers(slot, case):
    arrays = [np.ones(4), np.ones(4), np.ones(2), np.full(9, 0.25)]
    v = arrays[slot]
    if case == "unaligned":
        bad = np.ndarray(v.shape, dtype="f8", buffer=bytearray(v.nbytes + 1), offset=1)
        bad[:] = v
        arrays[slot] = bad
        with pytest.raises(ValueError, match="aligned"):
            grid._GRID(*arrays)
        return
    if case == "strided":
        arrays[slot] = v.repeat(2)[::2]
    elif case == "empty":
        arrays[slot] = v[:0]
    else:
        v[-1] = float(case)
    assert grid._GRID(*arrays) is None


@pytest.mark.parametrize("mode", ["log", "lin", "sqrt", "masked", "no-root"])
def test_search_trace(monkeypatch, mode):
    def run(enabled):
        e, d = example(9, 2)
        if mode in ("lin", "sqrt"):
            e.parameter.interp = mode
            e.parameter.min = 0.0
            e.parameter.max = 12.4
        if mode == "masked":
            d[0].mask_safe.data[:] = False
            d[1].counts_off.data = d[1].counts_off.data.astype(">f4")
        if mode == "no-root":
            e.parameter.max = 1e-6
        seen = []
        trial = a._Search.trial

        def observe(test, ds):
            result = a._TS(test, ds)
            seen.append((array(result), state(e, d)))
            return result

        def observe_grid(search):
            result = trial(search)
            seen.append((array(result), state(e, d)))
            return result

        with monkeypatch.context() as patch, rt.capture_dispatch() as log:
            if enabled:
                patch.setattr(a._Search, "trial", observe_grid)
            else:
                patch.setattr(a.Selection, "ts_asimov", observe)
            with (
                warnings.catch_warnings(record=True) as caught,
                rt.accelerate_gammapy_sensitivity(batch=True) if enabled else nullcontext(),
            ):
                warnings.simplefilter("always")
                result = e.run(d)
                final = state(e, d)
                predictions = [array(row.npred_signal().data) for row in d]
            if enabled:
                assert log[GRID] >= 90 and log[REF] >= 1
                assert len(seen) == sum(log.values())
        assert a.parameter.find_roots is a._FIND
        return (
            array(result),
            seen,
            final,
            predictions,
            [(w.category, str(w.message)) for w in caught],
        )

    stock = run(False)
    assert len(stock[1]) >= 101
    assert stock == run(True)


def test_changed_grid_discards_proposal(monkeypatch):
    e, d = example()
    original = grid.statistics

    def corrupt(*args):
        y = original(*args)
        y[0] = np.nextafter(y[0], np.inf)
        return y

    expected = e.run(d)
    monkeypatch.setattr(grid, "statistics", corrupt)
    with rt.accelerate_gammapy_sensitivity(batch=True), rt.capture_dispatch() as log:
        assert array(expected) == array(e.run(d))
    assert log[GRID] == 0 and log[SCALAR] > 90


def test_failure_restores_search_and_original_bindings():
    def run(active):
        e, d = example()
        seen = []

        def fail():
            seen.append(e.parameter.value)
            raise ValueError("no signal")

        d[0].npred_signal = fail
        with rt.accelerate_gammapy_sensitivity(batch=True) if active else nullcontext():
            with pytest.raises(ValueError, match="no signal"):
                e.run(d)
            assert a.parameter.find_roots is a._FIND and a._CURRENT.get() is None
        assert (
            a.Selection.ts_asimov is a._TS
            and a.Estimator.parameter_matching_significance is a._SEARCH
        )
        return seen, state(e, d)

    ref = run(False)
    assert len(ref[0]) == 1 and ref == run(True)


def test_no_stale_inputs_or_cross_search_reuse():
    e, d = example()
    with rt.accelerate_gammapy_sensitivity(batch=True):
        for k in (1.0, 2.0):
            d[1].counts_off.data[...] *= k
            with rt.capture_dispatch() as log:
                current = e.run(d)
            assert log[GRID] > 90
            with rt.use_backend("astropy"), rt.capture_dispatch() as control:
                assert array(e.run(d)) == array(current)
                assert not control


def test_block_boundary_preserves_sum_and_discards_failed_tail(monkeypatch):
    # 101 trials at width 129 fit exactly 20 complete spectra per call.
    rng = np.random.default_rng(3222026)
    rows, width = 41, 129
    shape = (width, 1, 1)
    x = np.linspace(1.01, 2, 101)
    off = rng.integers(0, 100, size=(rows, *shape)).astype(">i4")
    alpha = np.linspace(0.01, 0.8, rows * width).reshape(rows, *shape)
    mask = rng.random(off.shape) > 0.25
    mask[20] = False
    template = rng.uniform(size=rows * width)
    background = (off * alpha).ravel()
    anchors = np.ones(rows)
    plan = (
        template,
        background,
        anchors,
        list(zip(off, alpha, mask, strict=True)),
        np.zeros(shape),
    )
    kernel = grid._GRID
    sizes = []

    def observe(t, b, a, v):
        sizes.append((len(a), len(t) * len(v)))
        return kernel(t, b, a, v)

    monkeypatch.setattr(grid, "_GRID", observe)
    expected = np.array([a._statistic(plan, float(v)) for v in x])
    assert array(grid.statistics(plan, x)) == array(expected)
    assert sizes == [(20, 260580), (20, 260580), (1, 13029)]
    sizes.clear()
    anchors[-1] = x[-1]
    assert grid.statistics(plan, x) is None
    assert len(sizes) == 3
    assert not np.shares_memory(template, expected)
