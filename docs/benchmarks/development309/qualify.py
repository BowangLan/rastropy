"""Finite enumeration, sampled survey deletions and guarded size boundaries."""

import argparse
import itertools
import json
import resource

import numpy as np
from astropy.stats import jackknife_resampling
from run import CATALOG, digest, require, sha

import rastropy as rt
from examples.sdss_jackknife import measurements
from rastropy import _native as native
from rastropy.stats.jackknife import _admit, jackknife_stats


def compare(x, row, fn, ids):
    entries = np.array([fn(np.delete(x, i)) for i in ids])
    require(row[list(ids)].tobytes() == entries.tobytes(), fn.__name__)


def exhaustive():
    arrays = rows = 0
    for size in range(2, 8):
        for case in itertools.product((-1.0, 0.0, 1.0), repeat=size):
            x = np.array(case)
            matrix = jackknife_resampling(x)
            for f in (np.sum, np.median, np.var):
                actual = native.jackknife_rows(x, f is np.median, f is np.var)
                expected = f(matrix, axis=1)
                require(expected.tobytes() == actual.tobytes(), f.__name__)
                rows += size
            arrays += 1
    return dict(arrays=arrays, comparisons=rows)


def sample(x):
    n = len(x)
    ids = sorted(
        set(
            [0, 1, 7, 8, 127, 128, n // 2 - 1, n // 2, n - 2, n - 1]
            + np.random.default_rng(309).integers(0, n, size=53).tolist()
        )
    )
    result = dict(n=n, ids=ids, input=digest(x))
    for fn in [np.sum, np.median]:
        out = native.jackknife_rows(x, fn is np.median)
        compare(x, out, fn, ids)
        result[fn.__name__] = digest(out)
    return result


def limits():
    # Prevent an accidental reference fallback allocating a huge matrix.
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    cap = 4 * 2**30
    if soft != resource.RLIM_INFINITY:
        cap = min(cap, soft)
    resource.setrlimit(resource.RLIMIT_AS, (cap, hard))
    n = 2**24
    v = np.empty(n)
    v[::2] = 1.0
    v[1::2] = -1.0
    for f in (np.mean, np.median):
        require(_admit(v, f, 0.95), "requires the locked native profile")
        # Deleting one sign leaves an extra copy of its opposite.
        with rt.capture_dispatch() as log:
            a, b, s, ci = jackknife_stats(v, f)
        require(log["stats.jackknife_stats", "rust", f.__name__] == 1, "native")
        row = -v
        if f is np.mean:
            row /= n - 1
        from scipy.special import erfinv

        err = np.sqrt((n - 1) * np.mean(row * row))
        expected = np.sqrt(2.0) * erfinv(0.95) * np.array([-err, err])
        require(a == b == 0 and s == err and ci.tobytes() == expected.tobytes(), "large result")
        del row
    del v
    x = np.random.default_rng(309).normal(size=65536)
    rows = native.jackknife_rows(x, False, True)
    ids = [0, 1, 7, 63, 128, 8192, 32767, 32768, 65534, 65535]
    compare(x, rows, np.var, ids)
    for length, fn in [(65537, np.var), (n + 1, np.mean)]:
        bad = np.empty(length)
        require(not _admit(bad, fn, 0.95), "large guard")
        try:
            native.jackknife_rows(bad, False, fn is np.var)
        except ValueError:
            continue
        raise AssertionError("large buffer accepted")
    return dict(
        public_mean_and_median=n, variance=len(x), variance_ids=ids, declined=[65537, n + 1]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--sdss")
    args = parser.parse_args()
    result = dict(exhaustive=exhaustive())
    if args.sdss:
        from pathlib import Path

        source = Path(args.sdss)
        require(sha(source) == CATALOG, "catalog")
        result["survey"] = sample(measurements(source, "super")[1])
    if args.large:
        result["limits"] = limits()
    print(json.dumps(result, sort_keys=True, indent=2))
