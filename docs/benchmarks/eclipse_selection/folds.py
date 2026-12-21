"""Display both disjoint windows at fixed phases. Only plot coordinates are quantized."""

import base64

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_selection import phases, signals
from docs.benchmarks.eclipse_selection.sample import HERE

POINT = np.dtype([("peak", "<i2"), ("injection", "<i2"), ("mmag", "<i2"), ("flags", "u1")])
PHASE = 65534
FILTER = {"zg": 0, "zr": 1, "zi": 2}
PEAK, CENTER, OVERLAP, PARTIAL, FLAGGED = 4, 8, 16, 32, 64


def phase(t, period, center, width):
    half = period / 2
    delta = (t - center + half) % period - half
    # Determine inclusion at full resolution, before converting to display units.
    return delta / period, np.abs(delta) < width / 2


def compact(x, scale):
    q = np.rint(scale * x)
    require(np.isfinite(q).all() and np.all(np.abs(q) <= 32767), "plot range")
    return q.astype("<i2")


def encode(series, raw, sig, row, *, later, reference=None):
    if not (row["eligible"] and series.info["eligible"]):
        return None
    t, flux = series[:2]
    where = np.searchsorted(np.array([float(r["hjd"]) for r in raw]) - sig.origin, t)
    kept = [raw[i] for i in where]
    require(np.array_equal(np.array([float(r["hjd"]) for r in kept]) - sig.origin, t), "kept times")
    x, inside = phase(t, row["days"], row["center"], row["duration"])
    if later:
        require(int(inside.sum()) == row["phase_inside"], "later window count")
        require(int(phases.centered_ranks(-flux)[inside].sum()) == row["phase_sum"], "rank sum")
    else:
        require(
            int(inside.sum()) == row["in_transit"] and digest(inside) == reference, "first mask"
        )
    points = np.zeros(len(t), dtype=POINT)
    points["peak"] = compact(x, PHASE)
    points["mmag"] = compact(np.median(flux) - flux, 1000)
    flags = np.array([FILTER[r["filtercode"]] for r in kept], dtype="u1")
    flags[inside] |= PEAK
    flags[[int(r["catflags"]) != 0 for r in kept]] |= FLAGGED
    if row["case"] in signals.DEPTH:
        truth, member = phase(t, sig.period, sig.center, sig.seconds / 86400)
        points["injection"] = compact(truth, PHASE)
        flags[member] |= CENTER
        q = signals.coverage(t, np.array([float(r["exptime"]) for r in kept]), sig)
        require(
            np.count_nonzero(q > 0) == series.info["affected"] - series.info["lost"], "exposures"
        )
        flags[q > 0] |= OVERLAP
        flags[(q > 0) & (q < 1)] |= PARTIAL
    points["flags"] = flags
    return base64.b64encode(points.tobytes()).decode("ascii")


def display(pairs, rows):
    discovery = signals.load()
    validation = signals.load(HERE / "later.csv.xz")
    results = []
    for pair, r in zip(pairs, rows, strict=True):
        i, name, case = r["index"], r["source"], r["case"]
        require((pair.index, pair.case) == (i, case), "plot sequence")
        before, after = discovery[name], validation.get(name, [])
        sig = signals.assign(i, before)
        field = pair.block["science"]["bands"].get(r["selected"])
        first = field["sha256"]["mask"] if field else None
        encoded = []
        for later, raw in ((False, before), (True, after)):
            series = signals.prepare(raw, i, case, sig, later=later)
            encoded.append(encode(series, raw, sig, r, later=later, reference=first))
        results.append(encoded)
    return results
