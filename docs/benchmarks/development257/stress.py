"""Differential probes for signed near-ties and Python object input batches."""

import datetime as dt
import hashlib
import json
import warnings

import numpy as np
from astropy.time import Time, TimeDelta

import rastropy as r

SEED = 257
N = 65536


def same_dates(x, y):
    for a, b in [(x.jd1, y.jd1), (x.jd2, y.jd2)]:
        assert a.dtype == b.dtype == np.float64
        assert a.shape == b.shape and a.flags.num == b.flags.num and a.strides == b.strides
        assert a.tobytes() == b.tobytes()
    return hashlib.sha256(x.jd1.tobytes() + x.jd2.tobytes()).hexdigest()


def verify():
    rng = np.random.default_rng(SEED)
    d = rng.integers(-999999998, 999999998, N).astype(np.float64)
    us = rng.integers(-43199999999, 43199999999, N) + 0.5
    h = us / 1e6 / 86400.0
    a = np.tile(d, 3)
    b = np.concatenate([np.nextafter(h, -np.inf), h, np.nextafter(h, np.inf)])
    spans = TimeDelta(a, b, format="jd", scale="tt")
    wanted = spans.to_datetime()
    delta = np.array(
        [
            dt.timedelta(int(day), microseconds=int(micros))
            for day, micros in zip(d, rng.integers(0, 86400000000, N), strict=True)
        ]
    )
    times = np.array(
        [
            dt.datetime(1972, 1, 1, tzinfo=dt.timezone.utc if i % 2 else None)
            + dt.timedelta(microseconds=int(v))
            for i, v in enumerate(rng.integers(0, 50 * 365 * 86400000000, N))
        ]
    )
    reference_d = TimeDelta(delta)
    reference_t = Time(times)
    wanted_time = reference_t.to_datetime(timezone=dt.timezone.utc)
    with r.capture_dispatch() as calls, r.accelerate_datetime():
        got = spans.to_datetime()
        measured_d = TimeDelta(delta)
        measured_t = Time(times)
        aware = measured_t.to_datetime(timezone=dt.timezone.utc)
    assert calls == {
        ("time.timedelta", "rust", ""): 1,
        ("time.timedelta_input", "rust", ""): 1,
        ("time.datetime_input", "rust", ""): 1,
        ("time.datetime", "rust", "aware"): 1,
    }
    assert np.array_equal(wanted, got)
    assert np.array_equal(aware, wanted_time)
    assert all(
        a.tzinfo is b.tzinfo is dt.timezone.utc and a.fold == b.fold
        for a, b in zip(aware, wanted_time, strict=True)
    )
    return dict(
        seed=SEED,
        exact_duration_exports=len(got),
        exact_time_exports=len(aware),
        exact_duration_inputs=N,
        exact_time_inputs=N,
        duration_jd_sha256=same_dates(measured_d, reference_d),
        time_jd_sha256=same_dates(measured_t, reference_t),
        near_tie_results_sha256=hashlib.sha256(
            np.array([(x.days, x.seconds, x.microseconds) for x in got], dtype="<i4").tobytes()
        ).hexdigest(),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        print(json.dumps(verify(), indent=2))
