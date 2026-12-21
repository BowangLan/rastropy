"""Account for differing BLS transit times by reconstructing both center roundings."""

import argparse
import json
from fractions import Fraction
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.release_replay import public

HERE = public.HERE
HOSTS = ("x86", "arm", "apple")


def fused_table(step, sizes, limit):
    """Round the exact value of i * step + duration/2 once, using the supplied floats."""
    h = Fraction(float(step))
    return {
        w: np.array([float(i * h + Fraction(float(w * step / 2))) for i in range(limit + 1)])
        for w in sizes
    }


def rebuild(p, d, t, step, oversample):
    """Find the starting bin that reproduces each x86 time. Try both sides of the wrap."""
    require(p.shape == d.shape == t.shape and p.ndim == 1, "vectors")
    require(
        np.isfinite([p, d, t]).all() and np.all((p > d) & (d > 0) & (t >= 0) & (t < p)), "inputs"
    )
    require(0 < step and 0 < oversample <= 64 and np.all(p / step <= 4096), "grid")
    w = np.rint(d / step).astype(np.int64)
    require(np.min(w) >= oversample and np.array_equal(w * step, d), "durations")
    last = np.ceil(p / step).astype(np.int64) + oversample - w
    require(last.min() >= 0, "bins")
    limit = int(last.max())
    sizes = sorted(map(int, np.unique(w)))
    require(len(sizes) <= 32, "width count")
    tables = fused_table(step, sizes, limit)
    # The maximum possible center is strictly below 2p for these bands.
    require(np.all(last * step + 0.5 * d < 2 * p), "wrap count")
    picked = np.zeros(p.size, dtype=bool)
    result = np.zeros_like(t)
    alternate = 0
    for wraps in (0, 1):
        i = np.rint((t + wraps * p - 0.5 * d) / step).astype(np.int64)
        exact = (i * step + 0.5 * d) % p
        same = (i >= 0) & (i <= last) & (exact.view(np.uint64) == t.view(np.uint64))
        for width, lookup in tables.items():
            hit = np.flatnonzero(same & (w == width))
            fused = lookup[i[hit]] % p[hit]
            prior = picked[hit]
            require(np.array_equal(result[hit[prior]], fused[prior]), "ambiguous fused centers")
            alternate += int(prior.sum())
            result[hit] = fused
        picked |= same
    require(bool(picked.all()), "unresolved x86 time")
    return result, alternate


def memberships(t, p, d, c):
    """Same operation order as Astropy 7.2.4 BoxLeastSquares.transit_mask."""
    half = p[:, None] * 0.5
    return np.abs((t[None, :] - c[:, None] + half) % p[:, None] - half) < 0.5 * d[:, None]


def membership_differences(x, p, d, t, u, changes):
    unequal = []
    hits = 0
    n = len(x)
    for at in range(0, len(changes), 512):
        pick = changes[at : at + 512]
        left = memberships(x, p[pick], d[pick], t[pick])
        right = memberships(x, p[pick], d[pick], u[pick])
        bad = left != right
        hits += int(bad.sum())
        unequal.extend(pick[bad.any(axis=1)].tolist())
    return dict(
        compared=n * len(changes),
        changed_cells=hits,
        changed_trials=len(unequal),
        differing_indices=digest(np.asarray(unequal, dtype="<i8")),
        first=unequal[:10],
    )


def measure(folder):
    refs = {}
    for key in HOSTS:
        doc = json.loads((HERE / f"{key}.json").read_bytes())
        public.check(doc)
        refs[key] = doc["original"]["science"]
    require(refs["arm"] == refs["apple"], "ARM references")
    baseline = refs["x86"]
    tmodel, x, _, periods, widths = public.worker.prepare("j1637")[:5]
    p, d, t = (
        np.load(folder / f"{k}.npy", allow_pickle=False)
        for k in ("period", "duration", "transit_time")
    )
    for k, a in zip(("period", "duration", "transit_time"), (p, d, t), strict=True):
        require(a.dtype == np.float64 and digest(a) == baseline["sha256"][k], k)
    require(x[0] == 0 and np.array_equal(periods, p), "reference origin and grid")
    step = widths.min() / baseline["oversample"]
    u, ambiguous = rebuild(p, d, t, step, baseline["oversample"])
    print("Reconstructed", digest(u), "ARM", refs["arm"]["sha256"]["transit_time"], flush=True)
    require(digest(u) == refs["arm"]["sha256"]["transit_time"], "ARM array")
    idx = np.flatnonzero(t.view("u8") != u.view("u8"))
    require(len(idx) > 0, "expected different arrays")
    delta = np.abs(u - t)
    worst = int(delta.argmax())
    peak_ids = [r["index"] for r in baseline["ties"]]
    for i in [*peak_ids, worst]:
        for times in (t, u):
            mask = tmodel.transit_mask(x, p[i], d[i], times[i])
            require(
                np.array_equal(mask, memberships(x, p[[i]], d[[i]], times[[i]])[0]), "mask rule"
            )
            if i in peak_ids:
                require(digest(mask) == baseline["sha256"]["mask"], "tied mask")
    details = membership_differences(x, p, d, t, u, idx)
    return dict(
        files={k: sha(HERE / f"{k}.json") for k in HOSTS},
        periods=len(p),
        observations=len(x),
        x86=digest(t),
        arm=digest(u),
        step=float(step),
        changed=len(idx),
        ambiguous=ambiguous,
        indices=digest(idx.astype("<i8", copy=False)),
        worst=worst,
        max_days=float(delta[worst]),
        max_seconds=float(delta[worst] * 86400),
        worst_values=[float(t[worst]), float(u[worst])],
        changed_ties=[i for i in peak_ids if t[i] != u[i]],
        masks=details,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("arrays", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = measure(args.arrays)
    with args.output.open("xb") as f:
        f.write(canonical(result) + b"\n")
    print(result)
