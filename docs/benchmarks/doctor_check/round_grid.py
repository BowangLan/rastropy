"""Audit every weighted J1637 eclipse center against the other platforms' digests."""

import argparse
import csv
import io
import json
import math
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.doctor_check import arithmetic, centers, phase_choice
from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.release_replay import round_scalar, rounding
from docs.benchmarks.weighted_bls import study


def arrays(folder, key, band):
    output = {}
    for field in SCIENCE:
        value = np.load(folder / f"{key}-{field}.npy", mmap_mode="r", allow_pickle=False)
        require(
            value.dtype == "<f8" and value.shape == (band["sizes"][1],), "shape and binary64 type"
        )
        require(digest(value) == band["sha256"][field], field)
        output[field] = value
    return output


def exact(p, d, t, step, pad):
    """Use the rational lookup in blocks so validation also runs on smaller machines."""
    values = np.empty_like(t, subok=False)
    multiple = 0
    for i in range(0, len(t), 2_000_000):
        ids = slice(i, i + 2_000_000)
        part, count = rounding.rebuild(p[ids], d[ids], t[ids], step, pad)
        values[ids] = part
        multiple += count
    return values, multiple


def scalar(p, d, t, step, pad):
    require(hasattr(math, "fma"), "use Python 3.13 for independent scalar reconstruction")

    def fused(x, w, q):
        return math.fma(round_scalar.position(x, w, q, step, pad), step, w * 0.5) % q

    return np.fromiter(
        (fused(float(x), float(w), float(q)) for x, w, q in zip(t, d, p, strict=True)),
        dtype="<f8",
        count=len(t),
    )


def describe(x, y):
    require(x.dtype == y.dtype == "<f8" and x.shape == y.shape, "pair")
    require(np.isfinite(x).all() and np.isfinite(y).all(), "defined values")
    ids = np.flatnonzero(x.view("u8") != y.view("u8"))
    if not len(ids):
        return dict(count=0, max_abs=0.0, trial=None, x86=None, arm=None)
    delta = np.abs(x - y)
    i = int(ids[delta[ids].argmax()])
    return dict(count=len(ids), max_abs=float(delta[i]), trial=i, x86=float(x[i]), arm=float(y[i]))


def sorted_top(x, k):
    """Descending power with original period order on ties, including the cutoff."""
    require(x.ndim == 1 and 1 <= k <= len(x) and np.isfinite(x).all(), "ordered sample")
    cut = np.partition(x, -k)[-k]
    above = np.flatnonzero(x > cut)
    equal = np.flatnonzero(x == cut)[: k - len(above)]
    indices = np.concatenate((above, equal))
    return indices[np.lexsort((indices, -x[indices]))]


def compare_top(a, b):
    x, y = (sorted_top(z, 1000) for z in (a, b))
    return {
        str(k): dict(
            same_positions=int((x[:k] == y[:k]).sum()),
            same_trials=len(np.intersect1d(x[:k], y[:k])),
        )
        for k in (1, 10, 100, 1000)
    }


def reconstruct(folder, reference, key, series, band, other, *, crosscheck=False):
    first, second = arrays(folder, key, band), arrays(reference, key, other)
    fields = {k: describe(first[k], second[k]) for k in SCIENCE}
    require(
        fields["period"]["count"] == fields["duration"]["count"] == 0, "fixed periods and durations"
    )
    p, d, t = (first[k] for k in centers.FIELDS)
    u = second["transit_time"]
    pad = band["oversample"]
    step = min(band["widths"]) / pad
    center_only, multiple = exact(p, d, t, step, pad)
    if crosscheck:
        independently = scalar(p, d, t, step, pad)
        require(digest(independently) == digest(center_only), "scalar FMA")
    changed = np.flatnonzero(t.view("u8") != u.view("u8"))
    switches = np.flatnonzero(center_only.view("u8") != u.view("u8"))
    require(np.isin(switches, changed, assume_unique=True).all(), "centers")
    require(len(changed) == fields["transit_time"]["count"], "all center changes")
    peaks = study.ties.indices(band)
    require(np.array_equal(peaks, study.ties.indices(other)), "same maxima")
    x, y, e = series[:3]
    require(x[0] == 0 and len(x) == band["sizes"][0], "zero origin")
    model = BoxLeastSquares(x, y, dy=e)
    for vals, r in ((first, band), (second, other)):
        power = vals["power"]
        require(np.array_equal(np.flatnonzero(power == power.max()), peaks), "maximum set")
        require(float(power.max()) == r["peak"], "peak power")
        for j in [*peaks, fields["transit_time"]["trial"]]:
            if j is None:
                continue
            v = vals["transit_time"]
            mask = model.transit_mask(x, p[j], d[j], v[j])
            require(
                digest(mask) == digest(rounding.memberships(x, p[[j]], d[[j]], v[[j]])[0]),
                "mask rule",
            )
            if j == peaks[0]:
                require(digest(mask) == r["sha256"]["mask"], "winner mask")
                require(float(v[j]) == r["candidate"]["center"], "winner center")
    print(
        key,
        len(changed),
        "centers differ,",
        len(switches),
        "unexplained by final rounding",
        flush=True,
    )
    details, records = phase_choice.explain(series, first, second, band, switches)
    other_ids = np.setdiff1d(changed, switches, assume_unique=True)
    final = rounding.membership_differences(x, p, d, t, u, other_ids)
    swapped = rounding.membership_differences(x, p, d, t, u, switches)
    require(
        swapped["changed_cells"] == details.get("changed_detections", 0)
        and swapped["changed_trials"] == details.get("changed_masks", 0),
        "scalar and vector masks",
    )
    require(final["compared"] + swapped["compared"] == len(changed) * len(x), "membership coverage")
    worst = fields["transit_time"]["max_abs"]
    result = dict(
        periods=len(t),
        observations=len(x),
        step=step,
        fields=fields,
        ambiguous=multiple,
        x86=digest(t),
        arm=digest(u),
        center_only=digest(center_only),
        changed=len(changed),
        changed_ids=digest(changed.astype("<i8", copy=False)),
        peak_changes=[int(k) for k in peaks if t[k] != u[k]],
        max_seconds=worst * 86400,
        final_rounding=final,
        phase_choice=swapped,
        starts=details,
        ranks=compare_top(first["power"], second["power"]),
    )
    print(key, details, final, result["ranks"], flush=True)
    return result, records


def compare(folder, reference, other, *, crosscheck=False):
    stored = json.loads((folder / "x86.json").read_bytes())
    wheel, record = c.read(7)["x86312"]
    require(
        stored["native"] == wheel["native"] and stored["reference"] == record["reference_sha256"],
        "installed binaries",
    )
    base = stored["science"]
    series, meta = study.prepare(0, False)
    study.check_science(base, series, meta, "snr")
    fused = json.loads((reference / "arithmetic.json").read_bytes())
    require(fused["inputs"] == meta and fused["active"] == list(arithmetic.STEPS), "reconstruction")
    require(
        fused["base"] == arithmetic.SOURCE and fused["flags"] == list(arithmetic.FLAGS), "flags"
    )
    require(fused["variant"] == digest(arithmetic.variant(arithmetic.STEPS)), "four FMA operations")
    comparison = {}
    examples = []
    for k in BANDS:
        expected = {name: other["bands"][k]["sha256"][name] for name in SCIENCE}
        require(fused["hashes"][k] == expected, "matching ARM fields")
        comparison[k], rows = reconstruct(
            folder, reference, k, series, base["bands"][k], other["bands"][k], crosscheck=crosscheck
        )
        for row in rows:
            examples.append(dict(band=k, **row))
    return dict(
        inputs=digest(canonical(meta)),
        fields=comparison,
        reference=fused,
        x86=digest(canonical(base)),
        arm=digest(canonical(other)),
    ), examples


def table(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    for row in rows:
        w.writerow(dict(row, changes=" ".join(map(str, row["changes"]))))
    return out.getvalue().encode("ascii")


def files(folder, reference, other, crosscheck=False):
    audit, examples = compare(folder, reference, other, crosscheck=crosscheck)
    return {"rounding.json": canonical(audit) + b"\n", "phase_choices.csv": table(examples)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="x86-64 arrays from centers.py")
    p.add_argument("reference", type=Path, help="four-operation reconstruction from arithmetic.py")
    p.add_argument("--check", action="store_true")
    p.add_argument(
        "--scalar", action="store_true", help="also check every x86 center with math.fma"
    )
    options = p.parse_args()
    other = json.loads((c.HERE / "downloads/7/apple312.json").read_bytes())["stock"]["science"]
    for name, raw in files(
        options.folder, options.reference, other, crosscheck=options.scalar
    ).items():
        path = c.HERE / name
        if options.check:
            require(path.read_bytes() == raw, "rebuild " + name)
        else:
            path.write_bytes(raw)
