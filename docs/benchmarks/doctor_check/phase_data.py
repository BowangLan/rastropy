"""Check trial-level phase decisions and produce observation memberships for the figure."""

import csv
import itertools
import json
import math
from fractions import Fraction

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import arithmetic, downloads, switches
from docs.benchmarks.doctor_check.catalog import HERE
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.weighted_bls import study

ROUNDING = "941ab6708f1efc628db0439c0f79434d32a4e2904cb4527f4d5222790b1212c2"
SWITCHES = "8a862623ca1898f9ea2f442938dc1a18abf4ddaba8c1cac2ad5ddb5f7a2d4247"
SECONDS = 86400
STEP = 0.00005
DURATION = STEP * 10


def validate(experiment, audit, grids):
    require(experiment["phases"] == switches.PHASES, "choice data")
    reference = audit["reference"]
    require(experiment["inputs"] == reference["inputs"]["fingerprint"], "photometry")
    require(audit["inputs"] == digest(canonical(reference["inputs"])), "input record")
    for h in downloads.ARCHES:
        require(audit["x86" if h == "x86" else "arm"] == digest(canonical(grids[h])), "result")
    require(reference["base"] == arithmetic.SOURCE, "pinned C source")
    by_ops = {}
    for bits, result in zip(
        itertools.product((False, True), repeat=4), experiment["trials"], strict=True
    ):
        info = result["build"]
        active = tuple(itertools.compress(arithmetic.STEPS, bits))
        require(info["active"] == list(active), "each combination once")
        for k in ("base", "flags", "compiler"):
            require(info[k] == reference[k], "matched temporary builds")
        require(set(result["bands"]) == set(BANDS), "complete switch grids")
        by_ops[active] = result["bands"]
    for k in BANDS:
        a = audit["fields"][k]
        n = a["starts"]["count"]
        x, y = (grids[h]["bands"][k] for h in ("x86", "arm"))
        require(a["periods"] == x["sizes"][1] and a["observations"] == x["sizes"][0], "grid")
        require(a["step"] == STEP and a["ambiguous"] == 0, "all starts")
        require(a["changed"] == a["fields"]["transit_time"]["count"], "times")
        require(a["fields"]["duration"]["count"] == a["fields"]["period"]["count"] == 0, "fixed")
        for h, b in (("x86", x), ("arm", y)):
            require(a[h] == b["sha256"]["transit_time"], "center hashes")
        require(reference["hashes"][k] == {f: y["sha256"][f] for f in SCIENCE}, "all ARM arrays")
        final = a["final_rounding"]
        require(final["compared"] == (a["changed"] - n) * a["observations"], "mask coverage")
        require(final["changed_trials"] == final["changed_cells"] == 0, "final rounding masks")
        require(a["phase_choice"]["compared"] == n * a["observations"], "changed phase masks")
        for active, bands in by_ops.items():
            item = bands[k]
            fused = "bin" in active
            require(
                item["choices"] == ("A" if fused else "X") * n, "bin operation determines start"
            )
            require(
                [item[t] for t in ("x86", "arm", "other", "other_width")]
                == ([0, n, 0, 0] if fused else [n, 0, 0, 0]),
                "phase counts",
            )
            reduced = tuple(q for q in active if q in ("bin", "center"))
            require(item == by_ops[reduced][k], "sum and fold leave the fits unchanged")
            require(set(item["fields"]) == set(SCIENCE[1:]), "returned arrays")
            for field in SCIENCE[1:]:
                if field != "transit_time":
                    same = ("bin",) if fused else ()
                    require(
                        item["fields"][field] == by_ops[same][k]["fields"][field], "center effect"
                    )


def projected_bins(t, p, start, fused):
    """Reconstruct membership directly, without prefix sums or a search for maxima."""
    cycles = np.floor(t / p)
    if fused:
        if hasattr(math, "fma"):
            phase = np.fromiter((math.fma(-p, q, s) for q, s in zip(cycles, t, strict=True)), float)
        else:
            period = Fraction(p)
            phase = np.fromiter(
                (
                    float(Fraction(float(s)) - int(q) * period)
                    for s, q in zip(t, cycles, strict=True)
                ),
                float,
            )
    else:
        phase = t - cycles * p
    # Transform the one-based assignment to zero-based physical bins.
    raw = np.trunc(phase / STEP).astype(np.int64)
    edge = math.ceil(p / STEP) - 1
    require(np.all((0 <= raw) & (raw <= edge)), "folding")
    # The last original cell is overwritten by a copy of the first cell.
    normal = (raw < edge) & (raw >= start) & (raw < start + 10)
    padding = (raw < 10) & (raw + edge >= start) & (raw + edge < start + 10)
    require(not np.any(normal & padding), "one copy per observation")
    return normal | padding


def phase(r, band, t, model):
    p = float(r["period"])
    i = int(r["trial"])
    lo, hi, *_ = BANDS[band]
    df = 0.0005 / (hi * float(t[-1]))
    require(0 <= i and p == 1 / min(1 / hi + i * df, 1 / lo), "trial frequency")
    edge = math.ceil(p / STEP) - 1
    require(edge == int(r["last"]), "phase bins")
    result = dict(trial=i, band=band, period=p, edge=edge)
    starts = []
    masks = []
    fitted = []
    for k in ("x86", "arm"):
        start = int(r[k + "_bin"])
        require(0 <= start <= edge + 1, "start")
        mid = (
            start * STEP + DURATION / 2
            if k == "x86"
            else float(start * Fraction(STEP) + Fraction(DURATION / 2))
        )
        center = mid % p
        require(float(r[k + "_center"]) == center, "reconstructed midpoint")
        chosen = projected_bins(t, p, start, k == "arm")
        require(int(chosen.sum()) == int(r[k + "_binned"]), "binned count")
        fitted.append(chosen)
        mask = model.transit_mask(t, p, DURATION, center)
        require(int(mask.sum()) == int(r[k + "_mask"]), "transit mask")
        starts.append(start)
        masks.append(mask)
        result[k] = dict(
            center=center * SECONDS, start=start, count=int(mask.sum()), snr=r[k + "_snr"]
        )
    require(
        np.array_equal(*fitted) and r["same_binned_membership"] == "True",
        "both fits used the same data",
    )
    require(
        starts[0] != starts[1] and r["copied"] == str(set(starts) == {0, edge}), "different starts"
    )
    changed = np.flatnonzero(masks[0] != masks[1])
    require(changed.tolist() == list(map(int, r["changes"].split())), "changed observations")
    flags = fitted[0].astype(int) + 2 * masks[0] + 4 * masks[1]
    # Phase in seconds relative to the first detection. Use actual Astropy
    # mask bits at endpoints, never rounded seconds from the drawing.
    offsets = ((t + p / 2) % p - p / 2) * SECONDS
    ids = np.flatnonzero(flags)
    require(np.all((-12 <= offsets[ids]) & (offsets[ids] <= 52)), "plot extent")
    result.update(
        fitted=int(fitted[0].sum()),
        changed=len(changed),
        points=[[int(j), round(float(offsets[j]), 6), int(flags[j])] for j in ids],
    )
    return result


def load():
    require(
        sha(HERE / "rounding.json") == ROUNDING and sha(HERE / "switches.json") == SWITCHES,
        "evidence",
    )
    require(sha(HERE / "phase_choices.csv") == switches.PHASES, "phase choice records")
    audit = json.loads((HERE / "rounding.json").read_bytes())
    experiment = json.loads((HERE / "switches.json").read_bytes())
    _, _, grids, _ = downloads.read()
    validate(experiment, audit, grids)
    series, meta = study.prepare(0, False)
    require(meta["fingerprint"] == experiment["inputs"], "observations")
    model = BoxLeastSquares(*series[:3])
    with (HERE / "phase_choices.csv").open() as f:
        data = [phase(r, r["band"], series.time, model) for r in csv.DictReader(f)]
    trials = [(t["band"], t["trial"]) for t in data]
    require(len(set(trials)) == len(data), "unique trials")
    for key in BANDS:
        d = audit["fields"][key]
        rows = [r for r in data if r["band"] == key]
        require(len(rows) == d["starts"]["same_bins"] == d["starts"]["count"], "complete phases")
        affected = [r for r in rows if r["changed"]]
        ids = np.array([r["trial"] for r in affected], dtype="<i8")
        require(digest(ids) == d["phase_choice"]["differing_indices"], "affected trial identities")
        require(len(ids) == d["phase_choice"]["changed_trials"], "affected count")
        require(
            sum(r["changed"] for r in affected) == d["phase_choice"]["changed_cells"],
            "membership flips",
        )
        largest = max(abs(r["x86"]["center"] - r["arm"]["center"]) for r in rows)
        require(abs(largest - d["max_seconds"]) < 1e-12, "largest shift")
    with (study.base.archive.HERE / "epochs.csv").open() as f:
        original = [r for r in csv.DictReader(f) if r["name"] == meta["name"]]
    dates = np.array([float(r["hjd"]) for r in original])
    require(np.array_equal(dates - dates[0], series.time), "exposure order")
    obs = [[r["expid"], r["filtercode"], r["hjd"]] for r in original]
    return audit, dict(trials=data, observations=obs)
