"""Check a release installation, including the memory-intensive upper boundary."""

import gc
import hashlib
import warnings
from collections import Counter

import numpy as np
from astropy.nddata import NDDataRef, StdDevUncertainty

import rastropy as r
from rastropy import _native
from rastropy import _uncertainty as dispatch


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def array(a):
    return type(a), a.shape, a.strides, a.dtype.str, a.flags.num, hashlib.sha256(a).hexdigest()


def state(x, y, operation):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        out = getattr(x, operation)(y)
        err = out.uncertainty
        return (
            array(out.data),
            type(out.unit),
            str(out.unit),
            array(err.array),
            str(err.unit),
            err.parent_nddata is out,
            [(w.category, str(w.message)) for w in seen],
        )


def unit_cases():
    rng = np.random.default_rng(284)
    counts = Counter()
    with r.accelerate_uncertainties() as scope:
        for unit in dispatch._ALLOWED.values():
            for shape in ((4096,), (65, 67), (11, 13, 29)):
                a, b, s, t = rng.uniform(0.6, 3, (4, *shape))
                x = NDDataRef(a, unit=unit, uncertainty=StdDevUncertainty(s, copy=False))
                y = NDDataRef(b, unit=unit, uncertainty=StdDevUncertainty(t, copy=False))
                for op in ("add", "subtract", "multiply", "divide"):
                    for other in (x, y, 1.159 * (unit if unit is not None else 1.0)):
                        # Exercise aliased inputs as well as independent data.
                        with r.use_backend("astropy"):
                            expected = state(x, other, op)
                        actual = state(x, other, op)
                        require(actual == expected, (str(unit), shape, op))
                        counts[op] += 1
    require(len(dispatch._ALLOWED) == 31 and sum(counts.values()) == 1116, "unit coverage")
    require(scope.restored and scope.accepted == 1116 and scope.declined == 0, "unit routing")
    print("31 unit choices including unitless data", dict(counts))


def boundary(n):
    a = np.linspace(-1, 2, n, dtype="f8")
    q = NDDataRef(a, uncertainty=StdDevUncertainty(a, copy=False))

    def observe():
        return array(q.uncertainty.propagate(np.add, q, a, 0).array)

    before = array(a)
    expected = observe()
    with r.accelerate_uncertainties() as scope:
        got = observe()
    require(got == expected and array(a) == before, "boundary state")
    require(scope.restored and scope.accepted == int(n == 2**24), "boundary dispatch")
    require(scope.declined == int(n > 2**24), "boundary fallback")
    print(n, "elements matched,", scope.accepted, "native,", scope.declined, "delegated")


if __name__ == "__main__":
    require(_native.build_info()["profile"] == "release", "use a release wheel")
    unit_cases()
    for n in (2**24, 2**24 + 1):
        gc.collect()
        boundary(n)
