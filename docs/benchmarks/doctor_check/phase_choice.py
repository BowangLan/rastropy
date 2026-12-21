"""Trace different phase choices to individual exposure IDs on both architectures."""

import math
from collections import Counter

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, digest
from docs.benchmarks.weighted_bls import audit

NAMES = {"period": "days", "transit_time": "center"}


def replay(series, model, values, i, widths, fused):
    """Compare all eight values, bin IDs and the unbinned Astropy mask at a trial."""
    answer = audit.replay(*series[:3], float(values["period"][i]), widths, "snr", fused=fused)
    require(answer is not None, "scalar result")
    for k in SCIENCE:
        require(float(values[k][i]).hex() == float(answer[NAMES.get(k, k)]).hex(), "replay " + k)
    mask = model.transit_mask(series.time, answer["days"], answer["duration"], answer["center"])
    require(digest(mask) == answer["mask"], "Astropy mask")
    return answer, mask


def explain(series, first, second, band, indices):
    """Check every trial for which rounding the x86 center alone is insufficient."""
    model = BoxLeastSquares(*series[:3])
    counts = Counter()
    results = []
    step = min(band["widths"]) / 10
    require(band["oversample"] == 10, "oversample")
    for value in indices:
        i = int(value)
        a, m = replay(series, model, first, i, band["widths"], False)
        b, n = replay(series, model, second, i, band["widths"], True)
        last = math.ceil(a["days"] / step) - 1
        changed = np.flatnonzero(m != n).tolist()
        duplicate = a["bins"] == b["bins"] == 10 and {a["start"], b["start"]} == {0, last}
        require(a["start"] != b["start"], "same phase index")
        same = a["bin_digest"] == b["bin_digest"]
        counts["copied"] += int(duplicate)
        counts["same_bins"] += int(same)
        counts["changed_masks"] += bool(changed)
        counts["changed_detections"] += len(changed)
        counts["same_power"] += int(a["power"] == b["power"])
        counts["x86_start_zero"] += int(a["start"] == 0)
        counts["arm_start_zero"] += int(b["start"] == 0)
        result = dict(
            trial=i,
            period=a["days"],
            last=last,
            x86_bin=a["start"],
            arm_bin=b["start"],
            x86_center=a["center"],
            arm_center=b["center"],
            x86_snr=a["power"],
            arm_snr=b["power"],
            copied=duplicate,
            same_binned_membership=same,
            x86_binned=a["binned"],
            arm_binned=b["binned"],
            x86_mask=a["in_transit"],
            arm_mask=b["in_transit"],
            changes=changed,
        )
        results.append(result)
    return dict(count=len(indices), **counts), results
