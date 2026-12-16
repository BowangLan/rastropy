"""Rebuild both reference populations and rescore disputed trial windows."""

import json
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from astropy import timeseries
from astropy.timeseries.periodograms.bls import methods

import rastropy
from benchmarks import transit_survey as survey
from docs.benchmarks.development275.schedule import require, sha
from examples.short_transits import read_curves
from rastropy import _native

HERE = Path(__file__).resolve().parent


def rescore(args, index, reference, phase):
    """Independent scalar prefix sums and exhaustive loop in the C search order."""
    times, centered, weights, grid, durations, pad, like = args
    require(like and times.min() == 0 and pad == 10, "likelihood grid")
    p = float(grid[index])
    step = float(min(durations)) / pad
    wrap = math.ceil(p / step)
    last = wrap + pad
    y, w = [0.0] * (last + 1), [0.0] * (last + 1)
    total_y = total_w = 0.0
    visits = {}
    for row, (t, v, weight) in enumerate(zip(times, centered, weights, strict=True)):
        t, v, weight = map(float, (t, v, weight))
        pos = int((t - p * math.floor(t / p)) / step) + 1
        w[pos] += weight
        total_w += weight
        y[pos] += v * weight
        total_y += v * weight
        visits.setdefault(pos, []).append(row)
    for k in range(pad):
        y[wrap + k], w[wrap + k] = y[k + 1], w[k + 1]
        visits[wrap + k] = visits.get(k + 1, [])
    for k in range(1, last + 1):
        y[k] += y[k - 1]
        w[k] += w[k - 1]
    best = None
    windows = {}
    for duration in durations:
        width = math.floor(float(duration) / step + 0.5)
        for i in range(last - width + 1):
            weight = w[i + width] - w[i]
            rest = total_w - weight
            if min(weight, rest) < sys.float_info.epsilon:
                continue
            inside = y[i + width] - y[i]
            depth = (total_y - inside) / rest - inside / weight
            if depth < 0:
                continue
            score = 0.5 * weight * depth * depth
            if best is None or score > best["score"]:
                best = dict(
                    start=i,
                    width=width,
                    score=score,
                    epoch=math.fmod(i * step + 0.5 * (width * step), p) + reference,
                    visits=[
                        j for pos in sorted(visits) if i < pos <= i + width for j in visits[pos]
                    ],
                )
            windows[i, width] = score
    require(best["epoch"] == phase, "wrong reference epoch")
    return best, windows


def invoke(curves, adjustments, capture):
    # Derive both flux vectors on a single machine with baseline NumPy.
    bls, impl = timeseries.BoxLeastSquares, methods.bls_impl
    prepared = []
    n = 0

    def make(t, y, dy):
        nonlocal n
        for field, a in (("flux", y), ("error", dy)):
            for j, ulps in adjustments.get((n, field), []):
                a.view("i8")[j] += ulps
        n += 1
        return bls(t, y, dy=dy)

    def observe(*args):
        prepared.append(args)
        return impl(*args)

    with patch.object(timeseries, "BoxLeastSquares", make):
        if capture:
            with patch.object(methods, "bls_impl", observe):
                results = survey.search(curves)
        else:
            with rastropy.accelerate_transit_search(workers=1) as scope:
                results = survey.search(curves)
            require(scope.accepted == n == 32 and not scope.declined and scope.restored, "route")
    require(methods.bls_impl is impl and timeseries.BoxLeastSquares is bls, "restoration")
    return results, prepared


def audit(curves, data):
    changes = {}
    for i, field, j, delta in data["rounding"]["changes"]:
        changes.setdefault((i, field), []).append((j, delta))
    observations, details = {}, []
    trials = data["rounding"]["epochs"]
    for label, offsets in (("limited", {}), ("default", changes)):
        reference, prepared = invoke(curves, offsets, True)
        accelerated, _ = invoke(curves, offsets, False)
        for tier, count in survey.TIERS.items():
            stock = survey.state(reference[:count])
            actual = survey.state(accelerated[:count])
            require(stock == actual, "native result differs")
            require(
                dict(input=survey.input_state(curves[:count]), **stock)
                == data["rows"][label]["observations"][tier],
                "failed to reproduce the archived output",
            )
        observations[label] = []
        for i, k, new, old in trials:
            best, windows = rescore(
                prepared[i], k, float(curves[i][1][0].min()), new if offsets else old
            )
            result = reference[i][2]
            require(float(result.power[k]) == best["score"], "scalar score")
            observations[label].append((best, windows))
    for item, a, b in zip(trials, observations["default"], observations["limited"], strict=True):
        i, k, _, _ = item
        row = dict(source=curves[i][0], trial=k, period=float(prepared[i][3][k]))
        for label, (best, scores), (other, _) in (("default", a, b), ("limited", b, a)):
            opposite = scores[other["start"], other["width"]]
            require(best["score"] >= opposite, "missed larger score")
            row[label] = dict(
                **best,
                other_score=opposite,
                gap_ulps=(best["score"] - opposite) / math.ulp(best["score"]),
            )
        details.append(row)
    return dict(trials=details, native=sha(Path(_native.__file__)), driver=sha(Path(__file__)))


if __name__ == "__main__":
    record = json.loads((HERE / "rounding.json").read_bytes())["rounding"]
    with TemporaryDirectory() as directory:
        survey.prepare(Path(sys.argv[1]), Path(directory))
        stars = read_curves(Path(directory) / "stars.npz")
    print(json.dumps(audit(stars, record), indent=2, allow_nan=False))
