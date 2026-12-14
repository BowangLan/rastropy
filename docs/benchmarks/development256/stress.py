"""Compare the full bit patterns, masks, dtype and storage on an independent grid."""

import json
import math
import sys
import warnings
from collections import Counter
from pathlib import Path

import astropy.stats as a
import numpy as np
from astropy.table import Column

import rastropy as r
from rastropy import stats

NAMES = ("biweight_location", "biweight_midvariance", "biweight_scale")


def bits(a):
    return (type(a), a.shape, a.strides, a.flags.num, a.dtype.str, a.tobytes())


def compare(fn):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        val = fn()
    return bits(val), [(i.category, str(i.message)) for i in w]


def powers(rng):
    w = rng.uniform(0.001, 1, 200_000)
    q = rng.uniform(0.1, 4096, 200_000)
    assert np.array_equal(w**4, [math.pow(x, 4.0) for x in w])
    assert np.array_equal(q * q, q**2)
    assert np.array_equal([x**2 for x in q], [math.pow(x, 2.0) for x in q])
    fourth = int(np.count_nonzero(w**4 != (w * w) * (w * w)))
    second = int(np.count_nonzero(q * q != [x**2 for x in q]))
    assert fourth > 0 and second > 0
    return dict(samples=w.size, fourth_differs_from_repeat=fourth, scalar_square_differs=second)


def check(install):
    assert Path(r.__file__).resolve().is_relative_to(install)
    rng = np.random.default_rng(8531)
    report = powers(rng)
    counts = Counter()
    for width in (
        1,
        2,
        3,
        4,
        5,
        7,
        8,
        9,
        15,
        16,
        17,
        63,
        64,
        65,
        127,
        128,
        129,
        131,
        255,
        256,
        257,
        599,
        600,
        601,
        1024,
        4095,
        4096,
    ):
        n = max(257 // width + 1, 9)
        for style in (
            "dense",
            "negative",
            "quantized",
            "ties",
            "missing",
            "near",
            "dynamic",
            "offset",
        ):
            if style == "dynamic":
                x = np.ldexp(rng.uniform(-0.9, 0.9, (n, width)), rng.integers(-30, 31, (n, width)))
            elif style == "ties":
                x = rng.choice([-0.0, 0.0, -1.0, 1.0, -6.0, 6.0, -9.0, 9.0], (n, width))
            elif style == "near":
                x = 1 + np.spacing(1.0) * rng.integers(-5, 6, (n, width))
            elif style == "offset":
                x = 1e24 + rng.normal(0.0, 1e20, (n, width))
            else:
                x = rng.normal(-5 if style == "negative" else 12, 1.5, (n, width))
                if style == "missing":
                    x[:, 1::7] = np.nan
                if style == "quantized":
                    x = x.astype(">f4")
            for data, axis in ((x, -1), (x.T.copy(), 0)):
                before = bits(data)
                for name in NAMES:
                    for modified in (False, True) if name != "biweight_location" else (False,):
                        kw = dict(axis=axis, ignore_nan=style == "missing")
                        if name != "biweight_location":
                            kw["modify_sample_size"] = modified
                        ref = compare(lambda: getattr(a, name)(data, **kw))
                        with r.capture_dispatch() as d:
                            actual = compare(lambda: getattr(stats, name)(data, **kw))
                        assert ref == actual, (width, style, axis, name, modified)
                        assert d[("stats." + name, "rust", "axis")] == 1, (
                            width,
                            style,
                            axis,
                            name,
                            d,
                        )
                        counts["axis_calls"] += 1
                        counts["axis_elements"] += n
                        counts["axis_inputs"] += data.size
                        counts["axis_warnings"] += len(ref[1])
                assert before == bits(data)
            if style != "missing":
                for name in NAMES:
                    ys = r._native.segmented_biweight(
                        x.astype("f8").ravel(),
                        np.arange(n + 1, dtype=np.intp) * width,
                        "groups",
                        name != "biweight_location",
                        False,
                        False,
                    )
                    if name == "biweight_scale":
                        ys = np.sqrt(ys)
                    control = np.asarray([getattr(a, name)(Column(row, unit="mag")) for row in x])
                    assert ys.dtype == control.dtype and ys.tobytes() == control.tobytes(), (
                        width,
                        style,
                        name,
                    )
                    counts["grouped_elements"] += n
                    counts["grouped_inputs"] += x.size
    return dict(powers=report, counts=dict(counts))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(check(Path(sys.argv[1]).resolve()), indent=2))
