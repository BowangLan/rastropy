"""Exhaust a declared finite alphabet and check against a rational oracle."""

import json
import sys
import warnings
from fractions import Fraction as F
from functools import cache
from itertools import product
from pathlib import Path
from statistics import median

import astropy.stats as a
import numpy as np

import rastropy as r
from rastropy import stats

ALPHABET = (-9, -6, -1, 0, 1, 6, 9)


@cache
def oracle(multiset):
    x = list(map(F, multiset))
    c = median(x)
    deviations = [v - c for v in x]
    mad = median([abs(d) for d in deviations])
    if not mad:
        return float(c), 0.0, 0.0
    # Keep the full polynomial coefficients rational and include only accepted points.
    a1 = (6 * mad) ** 2
    a2 = (9 * mad) ** 2
    chosen = [(d, a1 - d * d) for d in deviations if d * d < a1]
    loc = c + sum(d * k * k for d, k in chosen) / sum(k * k for _, k in chosen)
    accepted = [d * d for d in deviations if d * d < a2]
    p = sum(s * (a2 - s) ** 4 for s in accepted)
    q = sum((a2 - s) * (a2 - 5 * s) for s in accepted)
    assert q
    return float(loc), float(len(x) * p / (q * q)), float(len(accepted) * p / (q * q))


def run(root):
    assert Path(r.__file__).resolve().is_relative_to(root)
    total = outputs = 0
    worst = 0.0
    calls = 0
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for width in range(1, 7):
            rows = list(product(ALPHABET, repeat=width))
            total += len(rows)
            repeats = max(1, (255 + len(rows) * width) // (len(rows) * width))
            samples = np.asarray(rows * repeats, dtype=np.int16)
            original = samples.tobytes()
            predictions = np.array([oracle(tuple(sorted(row))) for row in rows]).T
            for name, options, prediction in [
                ("biweight_location", {}, predictions[0]),
                ("biweight_midvariance", {}, predictions[1]),
                ("biweight_midvariance", dict(modify_sample_size=True), predictions[2]),
                ("biweight_scale", {}, np.sqrt(predictions[1])),
                ("biweight_scale", dict(modify_sample_size=True), np.sqrt(predictions[2])),
            ]:
                ref = getattr(a, name)(samples, axis=-1, **options)
                with r.capture_dispatch() as log:
                    got = getattr(stats, name)(samples, axis=-1, **options)
                assert log["stats." + name, "rust", "axis"] == 1
                assert type(got) is type(ref) is np.ndarray
                assert (got.dtype, got.shape, got.strides, got.flags.num) == (
                    ref.dtype,
                    ref.shape,
                    ref.strides,
                    ref.flags.num,
                )
                assert ref.tobytes() == got.tobytes() and samples.tobytes() == original
                assert not np.shares_memory(got, samples)
                rel = np.abs(got[: len(rows)] - prediction) / np.maximum(1.0, np.abs(prediction))
                assert np.max(rel) < 1e-12
                worst = max(worst, float(rel.max()))
                outputs += len(rows)
                calls += 1
    return dict(
        alphabet=list(ALPHABET),
        widths=[1, 2, 3, 4, 5, 6],
        ordered=total,
        multisets=oracle.cache_info().currsize,
        comparisons=outputs,
        native_calls=calls,
        max_scaled_error=worst,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
