"""Compare independent decimal and binary oracles and quantify single-float loss."""

import argparse
import gzip
import hashlib
import json
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import numpy as np
from astropy.time import Time
from study import CALLS, COLUMN, SEED, N

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from examples.julian_dates import convert


def exact(day, frac, mjd):
    # Start with an exact rational, then round once at each of the two
    # reference precisions. This uses neither Decimal nor Rust arithmetic.
    base = Fraction(int(day)) - (Fraction(4800001, 2) if mjd else 0)
    finer = 10 ** (29 if mjd else 27)
    coarse = 10**16
    units = round(Fraction(round((base + Fraction(frac)) * finer), finer) * coarse)
    whole, tail = divmod(units, coarse)
    return f"{whole}.{tail:016d}".rstrip("0").removesuffix(".") + (".0" if not tail else "")


def synthetic():
    rng = np.random.default_rng(SEED)
    bits = rng.integers(0, 1 << 52, 32768, dtype=np.uint64)
    powers = rng.integers(0, 1022, bits.size, dtype=np.uint64)
    powers[:16384] = rng.integers(966, 1023, 16384, dtype=np.uint64)
    signs = rng.integers(0, 2, bits.size, dtype=np.uint64)
    values = (bits | (powers << 52) | (signs << 63)).view("f8")
    # fractions of magnitude > 0.5 are outside the export contract.
    values[np.abs(values) > 0.5] *= 0.5
    values[:6] = [0.0, -0.0, -0.5, 0.5, -np.nextafter(0.5, 0.0), np.nextafter(0.5, 0.0)]
    times = Time(rng.integers(2410002, 2499998, bits.size).astype("f8"), values, format="jd")
    hashes = {}
    for name in ("jd", "mjd"):
        oracle = [exact(d, f, name == "mjd") for d, f in zip(times.jd1, times.jd2, strict=True)]
        stock = times.to_value(name, "str")
        require(stock.tolist() == oracle, "rational oracle")
        times.cache.clear()
        with rt.accelerate_time_scales(), rt.capture_dispatch() as calls:
            trial = times.to_value(name, "str")
        require(calls["time.output", "rust", name + ".text"] == 1, "export dispatch")
        require(trial.dtype == stock.dtype and trial.tobytes() == stock.tobytes(), "encoding")
        hashes[name] = hashlib.sha256(trial.tobytes()).hexdigest()
    # Precision-preserving Decimal controls for long fractional tails.
    text = np.array(
        [f"2451545.{i:019d}" for i in rng.integers(0, 10**19, size=32768, dtype=np.uint64)]
    )
    with localcontext() as ctx:
        ctx.prec = 34
        d = [Decimal(str(v)) for v in text]
        days = np.array([round(x) for x in d], float)
        parts = np.array([float(x - round(x)) for x in d])
    stock = Time(text, format="jd")
    with rt.accelerate_time_scales(), rt.capture_dispatch() as calls:
        trial = Time(text, format="jd")
    require(calls["time.input", "rust", "jd.text"] == 1, "input dispatch")
    for a, b, c in ((stock.jd1, trial.jd1, days), (stock.jd2, trial.jd2, parts)):
        require(a.tobytes() == b.tobytes() == c.tobytes(), "decimal split")
    return dict(splits=len(text), rendered=2 * len(values), hashes=hashes)


def observed(path):
    content = gzip.decompress(path.read_bytes())
    require(hashlib.sha256(content).hexdigest() == COLUMN, "column")
    data = np.frombuffer(content, dtype="S23").astype("S22")
    require(len(data) == N, "count")
    stock, output = convert(data)
    with rt.accelerate_time_scales(), rt.capture_dispatch() as calls:
        trial, jd = convert(data)
    require({"|".join(k): v for k, v in calls.items()} == CALLS, "routes")
    for a, b in ((trial.jd1, stock.jd1), (trial.jd2, stock.jd2), (jd, output)):
        require(a.dtype == b.dtype and a.tobytes() == b.tobytes(), "observed differences")
    plain = Time(data.astype("f8"), format="mjd", scale="utc")
    delta = np.abs((stock.jd1 - plain.jd1) + (stock.jd2 - plain.jd2)) * 86400e9
    return dict(
        n=N,
        different=int(np.count_nonzero(delta)),
        median_ns=float(np.median(delta)),
        max_ns=float(np.max(delta)),
        text_sha256=hashlib.sha256(jd.tobytes()).hexdigest(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", type=Path)
    args = parser.parse_args()
    print(json.dumps(observed(args.observed) if args.observed else synthetic(), sort_keys=True))
