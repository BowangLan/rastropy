"""Compare complete finite slices of the timestamp domain with Astropy."""

import hashlib
import json
import warnings
from contextlib import nullcontext
from datetime import date, timedelta
from itertools import islice
from pathlib import Path

import astropy
import erfa
import numpy as np
from astropy.time import Time
from astropy.utils import iers

import rastropy as r
from rastropy import _native

PATTERN = "%Y-%m-%dT%H:%M:%S.%fZ"


def ordinal_days():
    dt = date(1600, 1, 1)
    while dt.year < 2000:
        yield f"{dt.year}-{dt.timetuple().tm_yday:03d}"
        dt += timedelta(days=1)


def fractions():
    for width in range(1, 7):
        for number in range(10**width):
            yield f"2016-12-31T23:59:60.{number:0{width}d}Z"


def nanoseconds():
    # Fixed uniform grid including both ends, with a separate leap boundary.
    for second in ("59", "60"):
        for number in range(32768):
            fraction = (number * 999_999_999) // 32767
            yield f"2016-12-31T23:59:{second}.{fraction:09d}Z"


def snapshot(x):
    return [x.dtype.str, x.shape, x.strides, x.flags.num, x.base is None, x.tobytes()]


def observe(text, name):
    if name == "ordinal":
        t = Time.strptime(text, "%Y-%j", scale="tai")
    elif name == "fractions":
        t = Time.strptime(text, PATTERN, precision=6)
    else:
        t = Time(text, format="isot", precision=9)
    assert type(t) is Time
    printed = t.strftime("%Y%m%d-%j %H%M%S.%f")
    return (t.scale, t.precision, t.format), list(map(snapshot, (t.jd1, t.jd2, printed)))


def compare(name, stream, expected_rows):
    digest = hashlib.sha256()
    count = 0
    calls = []
    while batch := list(islice(stream, 32768)):
        text = np.array(batch)
        before = snapshot(text)
        for accelerated in (False, True):
            scope = r.accelerate_time_strings() if accelerated else nullcontext()
            with warnings.catch_warnings(), r.capture_dispatch() as routes, scope:
                warnings.simplefilter("error")
                observation = observe(text, name)
            assert before == snapshot(text)
            if not accelerated:
                assert not routes
                reference = observation
                continue
            assert observation == reference
            parse = "time.utc_strings" if name == "nanoseconds" else "time.strptime"
            for key in (parse, "time.strftime"):
                assert routes[key, "rust", "distinct"] == 1
            calls.append(sum(routes.values()))
            digest.update(before[-1])
            for part in observation[1]:
                digest.update(part[-1])
        count += len(batch)
    assert count == expected_rows and sum(calls) == 2 * len(calls)
    return {
        "rows": count,
        "batches": len(calls),
        "native_calls": sum(calls),
        "sha256": digest.hexdigest(),
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    iers.conf.auto_download = False
    print(
        json.dumps(
            {
                "versions": [astropy.__version__, np.__version__, erfa.__version__],
                "native_sha256": hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
                "ordinal": compare("ordinal", ordinal_days(), 146097),
                "fractions": compare("fractions", fractions(), 1111110),
                "nanoseconds": compare("nanoseconds", nanoseconds(), 65536),
            },
            indent=2,
        )
    )
