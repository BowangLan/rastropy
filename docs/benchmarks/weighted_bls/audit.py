"""Independently reconstruct one winning box in scalar binary64 on the study platform.

For post-fit diagnostics only. By default recreate the steps in Astropy 7.2.4's
fast BLS on Linux x86-64. With fused=True, use the four ARM multiply-adds.
This code does not call either periodogram engine.
"""

import math
import sys

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest


def accumulate(t, x, errors, period, step, padding, *, fused=False):
    """Use ordered additions and retain observation IDs, including overwrites during padding."""
    weights = np.ones(len(t)) if errors is None else 1.0 / np.asarray(errors, dtype=float) ** 2
    flux = np.asarray(x) - np.median(x)
    wrap = math.ceil(period / step)
    n = wrap + padding
    values, mass, ids = [0.0] * (n + 1), [0.0] * (n + 1), [[] for _ in range(n + 1)]
    total, baseline = 0.0, 0.0
    for i, (time, y, wi) in enumerate(zip(t, flux, weights, strict=True)):
        time, wi = float(time), float(wi)
        val = float(y) * wi
        total += wi
        baseline = math.fma(float(y), wi, baseline) if fused else baseline + val
        cycles = math.floor(time / period)
        phase = math.fma(-period, cycles, time) if fused else time - period * cycles
        index = 1 + int(phase / step)
        require(1 <= index <= n, "phase bin")
        ids[index].append(i)
        mass[index] += wi
        values[index] = math.fma(float(y), wi, values[index]) if fused else values[index] + val
    overwritten = sum(len(row) for row in ids[wrap : wrap + padding])
    for offset in range(padding):
        head, tail = offset + 1, wrap + offset
        ids[tail] = ids[head][:]
        mass[tail], values[tail] = mass[head], values[head]
    for i in range(1, n + 1):
        mass[i] += mass[i - 1]
        values[i] += values[i - 1]
    return mass, values, total, baseline, weights, ids, overwritten


def replay(t, x, errors, period, widths, objective, oversample=10, *, fused=False):
    """Select the first maximum across all durations and starts at this one trial."""
    require(objective in ("likelihood", "snr"), "objective")
    require(not fused or hasattr(math, "fma"), "fused scalar replay requires Python 3.13+")
    require(t[0] == min(t) == 0.0, "relative times")
    step = float(min(widths)) / oversample
    period = float(period)
    mass, flux, total, baseline, weights, ids, overwritten = accumulate(
        t, x, errors, period, step, oversample, fused=fused
    )
    best = None
    for width in widths:
        z = float(width) / step
        count = int(z) + int(z - int(z) >= 0.5)
        for i in range(len(mass) - count):
            j = i + count
            inside = mass[j] - mass[i]
            outside = total - inside
            if min(inside, outside) < sys.float_info.epsilon:
                continue
            part = flux[j] - flux[i]
            depth = (baseline - part) / outside - part / inside
            if depth < 0:
                continue
            error = math.sqrt(1 / inside + 1 / outside)
            snr = depth / error
            likelihood = 0.5 * inside * depth * depth
            score = likelihood if objective == "likelihood" else snr
            if best is None or score > best["power"]:
                duration = count * step
                mid = math.fma(i, step, duration * 0.5) if fused else i * step + duration * 0.5
                center = math.fmod(mid, period)
                best = dict(
                    days=period,
                    power=score,
                    depth=depth,
                    duration=duration,
                    center=center,
                    depth_err=error,
                    depth_snr=snr,
                    log_likelihood=likelihood,
                    start=i,
                    bins=count,
                    inside_weight=inside,
                    outside_weight=outside,
                )
    if best is None:
        return None
    first = best["start"] + 1
    used = [row for group in ids[first : first + best["bins"]] for row in group]
    binned = np.zeros(len(t), dtype=bool)
    binned[used] = True
    offset = np.abs((t - best["center"] + period / 2) % period - period / 2)
    mask = offset < best["duration"] / 2
    # This separate geometric calculation cannot affect the choice of window.
    minimum = float(min(weights))
    best.update(
        total_weight=total,
        minimum_weight=minimum,
        overwritten=overwritten,
        residual=best["outside_weight"] < minimum * 0.5,
        mask_weight=math.fsum(weights[mask]),
        binned=int(binned.sum()),
        in_transit=int(mask.sum()),
        duplicated=len(used) - int(binned.sum()),
        bins_only=int((binned & ~mask).sum()),
        mask_only=int((mask & ~binned).sum()),
        bins_only_indices=np.flatnonzero(binned & ~mask).tolist(),
        mask_only_indices=np.flatnonzero(mask & ~binned).tolist(),
        bin_digest=digest(binned),
        mask=digest(mask),
    )
    return best


def check(series, band, weighted):
    """Compare against measurements before disclosing any inferred weights."""
    c = band["candidate"]
    data = replay(
        series.time,
        series.flux,
        series.error if weighted else None,
        c["days"],
        band["widths"],
        band["objective"],
        band["oversample"],
    )
    require(data is not None, "winner must exist")
    for field in ("power", "depth", "duration", "center", "days"):
        require(data[field].hex() == float(c[field]).hex(), f"replay {field}")
    require(data["power"] == band["peak"], "replay peak")
    require(
        data["mask"] == band["sha256"]["mask"] and data["in_transit"] == band["inside"],
        "replay mask",
    )
    return data
