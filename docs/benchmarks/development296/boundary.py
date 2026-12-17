"""Exercise both public size limits with real, read-only uint8 arrays."""

import warnings

import numpy as np
from astropy.visualization import AsymmetricPercentileInterval
from study import require

import rastropy as rt
from rastropy import _native

OP = "visualization.AsymmetricPercentileInterval.get_limits"
SIZES = (65535, 65536, 65537, 268435455, 268435456, 268435457)


def observe(interval, image):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        value = interval.get_limits(image)
    require(type(value) is tuple and len(value) == 2 and not log, "unexpected result")
    require(all(type(x) is np.float64 for x in value), "scalar type")
    return np.asarray(value).tobytes()


def check(n):
    # Leave the zero background untouched. A lazy allocator can share its
    # zero pages. The stock path still copies and partitions the full array.
    image = np.zeros(n, dtype="u1")
    positions = [n - 1, n // 2, 0, n // 4, 3 * n // 4]
    points = [131, 255, 7, 201, 73]
    image[positions] = points
    image.flags.writeable = False

    # The first pair straddles the last zero, the other the very last rank.
    low = 100.0 * (n - 5.25) / (n - 1)
    high = np.nextafter(100.0, 0.0)
    q = np.true_divide((low, high), 100)
    require(tuple(np.floor((n - 1) * q)) == (n - 6, n - 2), "fixture ranks")
    selection = _native.image_limit_ranks(image, "u1", True, q.tolist())
    if n <= 268435456:
        count, neighbors = selection
        require(count == n and tuple(neighbors) == (0, 7, 201, 255), "private brackets")
    else:
        require(selection is None, "private upper bound")

    interval = AsymmetricPercentileInterval(low, high)
    before = AsymmetricPercentileInterval.get_limits
    stock = observe(interval, image)
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        candidate = observe(interval, image)
    backend, reason = ("rust", "") if 65536 <= n <= 268435456 else ("astropy", "reference")
    require(dict(calls) == {(OP, backend, reason): 1}, "public branch")
    require(candidate == stock and before is AsymmetricPercentileInterval.get_limits, "parity")
    require(
        not image.flags.writeable
        and np.count_nonzero(image) == 5
        and image[positions].tolist() == points,
        "input changed",
    )
    print(n, backend, candidate.hex(), flush=True)


if __name__ == "__main__":
    for size in SIZES:
        check(size)
