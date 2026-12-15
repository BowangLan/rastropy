"""Seeded stress test of the prepared float64 interface on the installed wheel."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import methods

import rastropy
from rastropy import _native


def fixture(rng, case):
    n = int(rng.integers(32, 384))
    t = rng.uniform(0.0, 300, n)
    t[0] = 0
    slopes = (-1074, -1022, -560, -540, -510, -440, -300, -240, -100, -1, 0, 20, 75, 97)
    scale = np.ldexp(1.0, slopes[(case // 6) % len(slopes)])
    mode = case % 6
    weights = np.exp2(rng.uniform(-16, 16, n))
    y = rng.uniform(-1, 1, n)
    if mode == 0:
        weights = np.exp2(rng.uniform(-66, 99, n))
    elif mode == 1:
        y = rng.choice([-1.0, 0.0, 0.0, 1.0], size=n)
        weights.fill(9e29)
    elif mode == 2:
        y = np.nextafter(np.full(n, 0.5), y)
        weights.fill(1.0)
    elif mode == 3:
        t = np.arange(n) / 8.0
        rng.shuffle(t)
        y = np.where(t % 2 < 0.5, -1.0, 1.0)
    elif mode == 4:
        y.fill(0.0)
        y[rng.integers(0, n)] = -1.0
        weights.fill(1e-15)
    else:
        t[1:] = np.nextafter(np.rint(t[1:] * 32) / 32, rng.integers(0, 2, n - 1) * 1024.0)
        y = np.abs(y)
    count = int(rng.integers(8, 25))
    periods = np.r_[
        2.0, np.nextafter(2.0, 0.0), np.nextafter(2.0, 3.0), rng.uniform(1.0, 4.0, count - 3)
    ]
    durations = np.r_[0.125, 0.375, np.nextafter(0.25, 0.0), 0.25, 0.125]
    rng.shuffle(periods)
    rng.shuffle(durations)
    oversample = int(rng.integers(1, 65))
    return (t, y * scale, weights, periods, durations, oversample)


def run():
    seed = 20261214
    rng = np.random.default_rng(seed)
    reference = methods.bls_impl
    accepted = Counter()
    trials = Counter()
    declines = Counter()
    digest = hashlib.sha256()
    with rastropy.accelerate_transit_search(workers=1) as scope:
        for case in range(2016):
            args = fixture(rng, case)
            old = [a.tobytes() for a in args[:5]]
            for likelihood in [True, False]:
                label = "likelihood" if likelihood else "snr"
                # Some no-model C slots are unspecified. Count whole-request
                # declines without comparing uninitialized memory.
                if _native.bls_likelihood(*args, likelihood) is None:
                    declines[label] += 1
                    continue
                expected = reference(*args, likelihood)
                actual = methods.bls_impl(*args, likelihood)
                assert len(expected) == len(actual) == 7 and scope.last_workers == 1
                for i, (a, b) in enumerate(zip(actual, expected, strict=True)):
                    assert type(a) is type(b) is np.ndarray
                    assert (a.shape, a.dtype, a.strides, a.flags.num) == (
                        b.shape,
                        b.dtype,
                        b.strides,
                        b.flags.num,
                    )
                    assert a.tobytes() == b.tobytes(), (case, label, i)
                    digest.update(b)
                accepted[label] += 1
                trials[label] += len(args[3])
            assert old == [a.tobytes() for a in args[:5]]
    assert scope.accepted == sum(accepted.values()) and not scope.declined
    assert scope.restored and methods.bls_impl is reference
    return dict(
        seed=seed,
        astropy=astropy.__version__,
        numpy=np.__version__,
        native=hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
        accepted=accepted,
        trials=trials,
        raw_declines=declines,
        output_bytes_sha256=digest.hexdigest(),
        restored=scope.restored,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    result = run()
    with cli.parse_args().output.open("x") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
    print(result)
