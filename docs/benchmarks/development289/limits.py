"""Exercise both KDE size cutoffs, a late alias edit and cache capacity."""

import gc
import json
import warnings

import numpy as np
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood
from study import KDE, require

import rastropy as rt

ORIGINAL = KDELikelihood.logLikelihood


def make(n):
    rng = np.random.default_rng(289)
    return KDELikelihood(rng.normal(900, 150, n), rng.normal(2500, 280, n))


def check(obj, x):
    value = obj.logLikelihood(x, 2500.0)
    expected = ORIGINAL(obj, x, 2500.0)
    require(
        type(value) is type(expected)
        and value.shape == expected.shape == (1,)
        and value.dtype == expected.dtype == np.dtype("f8")
        and value.flags.num == expected.flags.num
        and value.strides == expected.strides
        and value.tobytes() == expected.tobytes(),
        "result differs from stock",
    )
    return float(value[0])


def trial(n):
    obj = make(n)
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_lensing_kde(),
        warnings.catch_warnings(record=True) as seen,
    ):
        warnings.simplefilter("always")
        first = check(obj, 900.0)
        check(obj, 916.0)
        obj._PDF_kernel.dataset.T[-1] = [900.0, 2500.0]
        edited = check(obj, 900.0)
        require(first != edited and not seen, "last sample change or warning")
        if n == 2**22:
            # A second prepared lens evicts the first one at this size.
            check(make(128), 905.0)
            check(obj, 902.0)
    require(KDELikelihood.logLikelihood is ORIGINAL, "scope restoration")
    prep = 4 if n == 2**22 else 2
    expected = (
        {(KDE, "rust", "prepare"): prep, (KDE, "rust", "reuse"): 1}
        if 128 <= n <= 2**22
        else {(KDE, "lenstronomy", "reference"): 3}
    )
    require(calls == expected, "dispatch")
    return dict(rows=n, calls={k[-1]: v for k, v in calls.items()}, changed=first != edited)


if __name__ == "__main__":
    cases = []
    for n in (127, 128, 2**22, 2**22 + 1):
        cases.append(trial(n))
        gc.collect()
    print(json.dumps(cases, sort_keys=True, indent=2))
