"""Bit comparisons for signed, sparse and ill-conditioned ON/OFF likelihoods."""

import json
import warnings
from collections import Counter
from types import SimpleNamespace

import numpy as np

from rastropy import _gammapy_fits as g
from rastropy import _native


def same(a, b):
    assert a.dtype == b.dtype and a.shape == b.shape
    assert a.tobytes() == b.tobytes()


def check(columns, ratio, mask, counts):
    columns.setflags(write=False)
    before = columns.tobytes()
    raw = _native.wstat_profile(columns, ratio)
    assert before == columns.tobytes()
    if raw is None:
        counts["declined_trials"] += 1
        return
    assert raw.flags.owndata and not np.shares_memory(columns, raw)
    template, on, off, alpha = columns
    prediction, first, source, background = raw
    shape = (-1, 1, 1)
    same(prediction, template * ratio)
    signal = np.zeros_like(template) + template * ratio
    mu = g.stats.get_wstat_mu_bkg(on, off, alpha, signal)
    same(first, signal + (1 + alpha) * mu)
    same(background, np.where(off == 0, 1.0, mu))
    same(source, np.where(on == 0, 1.0, signal + alpha * mu))

    expected = g.stats.wstat(*(v.reshape(shape) for v in (on, off, alpha, signal)))
    terms = np.nan_to_num(expected).ravel()
    model = SimpleNamespace(spectral_model=SimpleNamespace(norm=None))
    ev = SimpleNamespace(
        _computation_cache=None,
        _cached_parameter_values_previous=[1.0],
        _cached_parameter_values=None,
        _compute_npred=None,
    )
    plan = g._Trial(model, ev, columns, mask)
    checked, total = plan.finish(raw)
    same(checked, prediction)
    same(total, np.sum(terms[mask]))
    assembled = 2.0 * (first + plan.on * np.log(source) + plan.off * np.log(background)) + plan.gof
    same(terms, assembled)
    counts["accepted_trials"] += 1
    counts["bins"] += on.size
    counts["selected"] += int(mask.sum())
    counts["negative_trials"] += int(ratio < 0)


def main():
    counts = Counter()
    rng = np.random.default_rng(3172026)
    assert _native.short_stack_fp_supported()
    smallest = np.nextafter(0.0, 1.0)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        for n in (1, 2, 5, 6, 8, 16, 31, 32, 33, 127, 128, 129, 1024, 8191, 8192, 8193, 65536):
            for i in range(12):
                x = rng.uniform(0.001, 100, n)
                on = rng.poisson(8, n).astype("f8")
                off = rng.poisson(35, n).astype("f8")
                if i % 3:
                    on[::3], off[1::4] = 0, 0
                if i % 2:
                    x[::7] = -0.0
                a = rng.uniform(0.01, 1, n)
                ratio = rng.uniform(-10, 10)
                check(np.stack([x, on, off, a]), ratio, rng.random(n) < 0.73, counts)
        for signal in [-0.0, 0.0, smallest, 1e-30, 1.0, 1e30]:
            for on, off in [
                (0.0, 0.0),
                (-0.0, 1.0),
                (1.0, 0.0),
                (smallest, smallest),
                (1.0, 1.0),
                (1e20, 1e20),
            ]:
                for a in [1e-20, 1 / 12, 1.0, 1e10]:
                    for ratio in [-1e60, -1.0, -1e-60, 1e-60, 1.0, 1e60]:
                        c = np.array([[signal], [on], [off], [a]])
                        check(c, ratio, np.array([bool(counts["bins"] % 2)]), counts)
        assert not seen, [(w.category, str(w.message)) for w in seen]
    assert counts["bins"] > 1_000_000 and counts["declined_trials"] > 0
    for row, low, high in [(0, 0.0, 1e30), (1, 0.0, 1e20), (2, 0.0, 1e20), (3, 1e-20, 1e10)]:
        for v in [np.nextafter(low, -np.inf), np.nextafter(high, np.inf), np.inf, -np.inf, np.nan]:
            columns = np.ones((4, 1025))
            columns[row, -1] = v
            assert _native.wstat_profile(columns, 1.01) is None
            counts["late_rejections"] += 1
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
