"""Isolate fused operations on the periods where the winning start changed."""

import argparse
import csv
import itertools
import math
import tempfile
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import arithmetic, catalog
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.weighted_bls import study

PHASES = "42488ed575e5d77890de0fe783b119a24d1acbf54c1e2f6df90efa52f998642f"


def select(series, folder):
    path = folder / "phase_choices.csv"
    require(sha(path) == PHASES, "phase trials")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    groups = {}
    for k in BANDS:
        p, widths, _ = grid(k, np.ptp(series.time))
        group = [r for r in rows if r["band"] == k]
        ids = np.array([int(r["trial"]) for r in group])
        require(np.all(np.diff(ids) > 0) and 0 <= ids[0] <= ids[-1] < len(p), "trial order")
        periods = p[ids]
        require(np.array_equal(periods, [float(r["period"]) for r in group]), "period array")
        require(len(widths) and 0 < widths.min() <= widths.max() < periods.min(), "durations")
        groups[k] = periods, widths, group
    require(sum(len(g[-1]) for g in groups.values()) == len(rows), "all periods")
    return groups


def measure(func, series, periods, widths):
    t, mag, err = series[:3]
    y, w = mag - np.median(mag), 1.0 / err**2
    require(t.shape == y.shape == w.shape == (897,) and min(t) == 0, "relative times")
    require(np.isfinite([t, y, w]).all() and np.all(w > 0), "photometry")
    out = np.full((7, len(periods)), np.nan)
    status = func(len(t), t, y, w, len(periods), periods, len(widths), widths, 10, 0, *out)
    require(status == 0 and np.isfinite(out).all(), "complete fits")
    return dict(zip(SCIENCE[1:], out, strict=True))


def identify(p, step, duration, center, fused):
    """Recover a unique start index with the same rounding as the specified build."""
    width = round(duration / step)
    require(width * step == duration and width >= 10, "width")
    last = math.ceil(p / step) + 10 - width
    require(last * step + duration / 2 < 2 * p, "wraps")
    options = []
    for wraps in (0, 1):
        i = round((center + wraps * p - duration / 2) / step)
        if 0 <= i <= last:
            mid = math.fma(i, step, duration / 2) if fused else i * step + duration / 2
            if mid % p == center:
                options.append(i)
    require(len(options) == 1, "unique start")
    return options[0], width


def describe(values, periods, widths, rows, active):
    mid = "center" in active
    starts = []
    step = float(min(widths)) / 10
    for j, r in enumerate(rows):
        d = float(values["duration"][j])
        z = float(values["transit_time"][j])
        i, count = identify(float(periods[j]), step, d, z, mid)
        if not active or active == arithmetic.STEPS:
            prefix = "arm" if active else "x86"
            require(i == int(r[prefix + "_bin"]), "recorded start")
            require(z == float(r[prefix + "_center"]), "recorded center")
            require(values["power"][j] == float(r[prefix + "_snr"]), "recorded SNR")
        if count != 10:
            starts.append("W")
        elif i == int(r["x86_bin"]):
            starts.append("X")
        elif i == int(r["arm_bin"]):
            starts.append("A")
        else:
            starts.append("?")
    labels = "".join(starts)
    return dict(
        x86=labels.count("X"),
        arm=labels.count("A"),
        other=labels.count("?"),
        other_width=labels.count("W"),
        choices=labels,
        fields={f: digest(a) for f, a in values.items()},
    )


def experiment(folder):
    require(hasattr(math, "fma"), "use Python 3.13")
    series, meta = study.prepare(0, False)
    selected = select(series, folder)
    batches = []
    for mask in itertools.product((False, True), repeat=len(arithmetic.STEPS)):
        active = tuple(itertools.compress(arithmetic.STEPS, mask))
        with tempfile.TemporaryDirectory() as tmp:
            func, info = arithmetic.build(Path(tmp), active)
            outcome = {}
            for k, (p, widths, rows) in selected.items():
                values = measure(func, series, p, widths)
                outcome[k] = describe(values, p, widths, rows, active)
        print(
            active,
            [(d["x86"], d["arm"], d["other"], d["other_width"]) for d in outcome.values()],
            flush=True,
        )
        batches.append(dict(build=info, bands=outcome))
    return canonical(dict(inputs=meta["fingerprint"], phases=PHASES, trials=batches)) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=catalog.HERE)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    raw = experiment(options.folder)
    dest = options.folder / "switches.json"
    if options.check:
        require(dest.read_bytes() == raw, "operation comparison")
    else:
        with dest.open("xb") as file:
            file.write(raw)
