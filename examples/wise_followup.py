"""Retain every WISE two-visit candidate and list other single-visit alerts separately."""

import argparse
import csv
import math
from pathlib import Path
from typing import NamedTuple

import numpy as np
from astropy.stats import bayesian_blocks

from examples import infrared_search as survey


class Alert(NamedTuple):
    visit: int
    date: float
    score: float


def extra(times, flux, errors, choice, bases):
    """Choose one isolated joint high visit only if the original search found no run."""
    if choice.peak is not None or bases is None:
        return None
    joint = bases[0].high & bases[1].high
    if len(joint) != len(times) or np.any(joint[1:] & joint[:-1]):
        raise ValueError("inconsistent two-visit decision")
    best = None
    for i in np.flatnonzero(joint):
        score = 0.0
        for y, s, base in zip(flux, errors, bases, strict=True):
            scale = max(base.scatter, math.hypot(base.error, s[i]))
            score += float(y[i] - base.mean) / scale
        if best is None or score > best.score:
            best = Alert(int(i), float(times[i]), score)
    return best


def review(visits, choices, states):
    """Return one aligned optional follow-up per source. No second fit is needed."""
    alerts = []
    for p, a, b, choice, states_i in zip(
        visits.parents, visits.offsets[:-1], visits.offsets[1:], choices, states, strict=True
    ):
        if p != choice.parent or b - a != choice.visits or (states_i is None) != (b - a < 2):
            raise ValueError("unaligned WISE source")
        alerts.append(
            extra(visits.times[a:b], visits.flux[:, a:b], visits.errors[:, a:b], choice, states_i)
        )
    return alerts


def run(exposures, output, blocks=bayesian_blocks):
    visits, _ = survey.prepare(*survey.read(exposures))
    choices, bases = survey.detect(visits, survey.fit(visits, blocks))
    alerts = review(visits, choices, bases)
    with output.open("x", encoding="ascii", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["parent", "visits", "passes", "kind", "date", "score"])
        for p, a in zip(choices, alerts, strict=True):
            lead = p.peak if p.peak is not None else a
            if lead is not None:
                rule = "run" if p.peak is not None else "review"
                writer.writerow([p.parent, p.visits, int(p.passes), rule, lead.date, lead.score])
    return sum(p.peak is not None for p in choices), sum(a is not None for a in alerts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "exposures", type=Path, help="Local FITS file prepared for examples.infrared_search"
    )
    cli.add_argument(
        "output", type=Path, help="New CSV of existing runs and single-visit review alerts"
    )
    cli.add_argument("--rust", action="store_true", help="Import Bayesian Blocks from Rastropy")
    opts = cli.parse_args()
    blocks = bayesian_blocks
    if opts.rust:
        from rastropy.stats import bayesian_blocks as blocks
    runs, alerts = run(opts.exposures, opts.output, blocks)
    print(f"{runs:,} original candidates and {alerts:,} additional alerts for review")
