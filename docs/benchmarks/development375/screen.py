"""Compare selected byte patterns and fitted endpoints with deterministic inputs."""

import warnings
from collections import Counter
from itertools import product

import numpy as np
from astropy.utils.masked import Masked
from astropy.visualization import ZScaleInterval

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from rastropy import _image_limits, _zscale


def words(code, endian):
    # Every 16-bit prefix, including both signs and all float exponents.
    # Repeat with three fixed suffixes and a deterministic random suffix.
    width = int(code[1])
    size = 8 * width - 16
    keys = np.arange(65536, dtype="u8")
    rng = np.random.default_rng(74082026)
    rng.shuffle(keys)
    tail = (1 << size) - 1
    for k in range(4 if size else 1):
        low = (0, 1, tail, rng.integers(tail + 1, size=65536, dtype="u8"))[k]
        bits = (keys << size) | low
        yield bits.astype(endian + "u" + code[1]).view(endian + code)


def observe(call):
    with warnings.catch_warnings(record=True) as events:
        warnings.simplefilter("always")
        try:
            result = call()
        except Exception as exc:
            outcome = ("error", type(exc), str(exc))
        else:
            outcome = (
                "ok",
                tuple((type(x), np.asarray(x).dtype.str, np.asarray(x).tobytes()) for x in result),
            )
    return outcome, tuple((e.category, str(e.message)) for e in events)


def screen():
    totals = Counter()
    idx = np.arange(65536)
    bad = ((idx // 256) % 7 == 2) | (idx % 13 < 3)
    counts = (1, 4, 511, 1000, 2048, 32768, 65536)
    fits = (1, 4, 511, 1000, 2048)
    original = ZScaleInterval.get_limits
    with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
        require(ZScaleInterval.get_limits is not original, "binding")
        for endian, code in product("<>", ("u2", "i2", "u4", "i4", "u8", "i8", "f4", "f8")):
            for array in words(code, endian):
                before = array.tobytes()
                array.flags.writeable = False
                for values in (array, np.ma.array(array, mask=bad), Masked(array, mask=bad)):
                    valid = ZScaleInterval._process_values(values)
                    for m in counts:
                        z = ZScaleInterval(n_samples=m)
                        step = int(max(1.0, valid.size / m))
                        expected = valid[::step][:m]
                        actual = _zscale._sample(z, values, _image_limits._PROCESS)
                        case = (endian, code, m, type(values))
                        require(type(actual) is np.ndarray and actual.dtype == expected.dtype, case)
                        require(actual.tobytes() == expected.tobytes(), case)
                        totals["samples"] += 1
                        if m in fits:
                            ref, warnings1 = observe(lambda: original(z, values))
                            out, warnings2 = observe(lambda: z.get_limits(values))
                            require(ref == out and warnings1 == warnings2, case)
                            totals[ref[0]] += 1
                            totals["warnings"] += len(warnings1)
                require(array.tobytes() == before and not array.flags.writeable, "input mutation")
                totals["arrays"] += 1
    require(ZScaleInterval.get_limits is original, "restoration")
    require(calls == {(_zscale._OP, "rust", "sample"): totals["ok"] + totals["error"]}, "route")
    print(dict(totals))


if __name__ == "__main__":
    screen()
