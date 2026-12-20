"""Display observations, selected date ranges, scores and shuffled control counts."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_survey import check, convert, signals
from docs.benchmarks.infrared_survey.archive import HERE


def curve(v, sl, bounds, state, band):
    t = v.times[sl]
    y, s = v.flux[band, sl], v.errors[band, sl]
    output = dict(
        flux=y.tolist(),
        error=s.tolist(),
        above=[],
        level=None,
        start=[],
        end=[],
        edges=[],
    )
    if bounds is not None:
        ref = state[band]
        edges = bounds[band]
        # Edges can lie between visits, including in a long observing gap.
        output.update(
            above=np.flatnonzero(ref.high).tolist(),
            level=ref.mean,
            edges=edges.tolist(),
            start=np.r_[0, np.searchsorted(t, edges[1:-1])].tolist(),
            end=np.r_[np.searchsorted(t, edges[1:-1]), len(t)].tolist(),
        )
    return output


def prepare(doc, measured):
    visits, fits, choices, states, _ = measured
    require(check.arrays(*visits) == doc["inputs"]["visits"], "display measurements")
    labels = convert.labels(HERE)
    hosts = []
    for i, (c, ref, trial, bands, state) in enumerate(
        zip(choices, labels, doc["scores"]["by_host"], fits, states, strict=True)
    ):
        decision = signals.classification(c, ref)
        sl = slice(*visits.offsets[i : i + 2])
        status = "short" if c.visits < 2 else "none"
        if c.peak:
            status = "match" if decision["matched"] else "outside"
        group = next(k for k, val in signals.strata([decision]).items() if val["n"])
        hosts.append(
            dict(
                id=c.parent,
                name=ref["Name"],
                reference=float(ref["RefTime"]),
                times=visits.times[sl].tolist(),
                exposures=visits.counts[sl].tolist(),
                band=[curve(visits, sl, bands, state, b) for b in (0, 1)],
                status=status,
                group=group,
                passes=c.passes,
                n=c.visits,
                offset=decision["delta"],
                candidate=c.peak,
                shuffled=trial["matched"],
                intervals=[[float(ref["start" + k]), float(ref["end" + k])] for k in ("W1", "W2")],
            )
        )
    require(len(hosts) == 823 and sum(x["n"] for x in hosts) == 11076, "chart totals")
    return hosts


def samples_csv(hosts):
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(
        [
            "parent",
            "mjd",
            "exposures",
            *(
                band + "_" + field
                for band in ("w1", "w2")
                for field in (
                    "flux",
                    "error",
                    "block_start_mjd",
                    "block_end_mjd",
                    "excess",
                    "baseline",
                )
            ),
        ]
    )
    for host in hosts:
        for k, time in enumerate(host["times"]):
            row = [host["id"], time, host["exposures"][k]]
            for y in host["band"]:
                row += [y["flux"][k], y["error"][k]]
                if host["n"] < 2:
                    row += [None] * 4
                else:
                    j = next(i for i, b in enumerate(y["end"]) if b > k)
                    row += [*y["edges"][j : j + 2], int(k in y["above"]), y["level"]]
            writer.writerow(row)
    return text.getvalue()


def display(hosts):
    """Round only for drawing. Keep full values in the downloadable tables."""
    rows = []
    for h in hosts:
        bands = []
        for y in h["band"]:
            bands.append(
                dict(
                    flux=[float(f"{v:.8g}") for v in y["flux"]],
                    error=[float(f"{v:.8g}") for v in y["error"]],
                    above=y["above"],
                    level=y["level"],
                )
            )
        rows.append(dict(h, band=bands))
    return rows
