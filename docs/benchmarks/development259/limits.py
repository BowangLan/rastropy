"""Opt-in, full-size Column boundary comparison. Allow at least 2 GiB of RAM."""

import hashlib
import json
import warnings

import astropy
import numpy as np
from astropy.table import Column

import rastropy as r

LIMIT = 32_000_000
MIN, MAX = -(2**63), 2**63 - 1


def digest(array):
    return hashlib.sha256(memoryview(array).cast("B")).hexdigest()


def state(column):
    return (
        type(column),
        column.dtype.str,
        column.shape,
        column.strides,
        column.flags.num,
        type(column.base),
        tuple(sorted(vars(column))),
        column.name,
        repr(vars(column).get("_meta")),
    )


def check(n, length, route):
    data = np.full(n, MAX, dtype=np.int64)
    # Begin with MAX. Both groups of equal keys recur in separated blocks.
    period = 2 * length
    cycles, tail = divmod(n, period)
    if cycles:
        data[: cycles * period].reshape(-1, period)[:, length:] = MIN
    if tail > length:
        data[cycles * period + length :] = MIN
    source = digest(data)
    data.flags.writeable = False
    ref, test = (Column(data, name="key", copy=False) for _ in range(2))
    original = Column.argsort
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        stock = ref.argsort(kind="stable")
        with r.accelerate_column_sort(), r.capture_dispatch() as counts:
            actual = test.argsort(kind="stable")
    assert Column.argsort is original
    assert counts == ({("column.argsort", "rust", route): 1} if route else {})
    assert state(test) == state(ref) and state(actual) == state(stock)
    assert actual.flags.owndata and not np.shares_memory(actual, data)
    assert actual.dtype == np.dtype(np.intp) and actual.shape == (n,)
    assert np.array_equal(stock, actual) and digest(data) == source
    # Independent oracle for the position of every row in the stable partition.
    # All MIN rows precede all MAX rows. Within either class, the j-th row
    # is in cycle j // length at offset j % length in its half of that cycle.
    nmin = cycles * length + max(0, tail - length)
    for start, size, offset in ((0, nmin, length), (nmin, n - nmin, 0)):
        for first in range(0, size, 262_144):
            j = np.arange(first, min(first + 262_144, size), dtype=np.intp)
            expected = period * (j // length) + offset + j % length
            assert np.array_equal(actual[start + first : start + first + len(j)], expected)
    if n > LIMIT:
        # Bypass the outer size check to exercise native refusal and non-write.
        before = digest(actual)
        assert r._native.index_order(data, actual.view(np.ndarray), 0) is None
        assert digest(actual) == before and digest(data) == source
    return dict(
        rows=n, run_length=length, route=route or "stock", input=source, order=digest(actual)
    )


def main():
    if not __debug__:
        raise RuntimeError("This test requires enabled assertions")
    cases = [
        (LIMIT - 1, 32, "runs"),
        (LIMIT, 1, "radix"),
        (LIMIT, LIMIT, "ascending"),
        (LIMIT + 1, 1, None),
    ]
    results = [check(*case) for case in cases]
    print(
        json.dumps(dict(astropy=astropy.__version__, numpy=np.__version__, cases=results), indent=2)
    )


if __name__ == "__main__":
    main()
