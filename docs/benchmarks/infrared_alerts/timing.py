"""Pair the follow-up timings with the exact fits that generated the alert tables."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import records, study, verify
from docs.benchmarks.infrared_cadence import graphic
from docs.benchmarks.infrared_cadence.analysis import csv_text
from docs.benchmarks.infrared_cadence.report import REPO, paired_tables


def stages(visits):
    """Sum the eight scored executions per primary arm. These shares add to one."""
    totals = {}
    for clock in study.prior.CLOCKS:
        totals[clock] = {}
        for arm in ("stock", "rust"):
            workers = [v for v in visits if v["arm"] == arm and v["round"] > 0]
            require([w["round"] for w in workers] == list(range(1, 9)), "primary rounds")
            total = sum(w[clock] for w in workers)
            times = {p: sum(w[p + "_" + clock] for w in workers) for p in study.PARTS}
            require(total == sum(times.values()) and min(times.values()) > 0, "complete stages")
            totals[clock][arm] = {p: t / total for p, t in times.items()}
    return totals


def report(data, publication, shares):
    h = data["header"]
    python, reference, numpy = h["runtime"]["versions"]
    sample = data["reference"]["result"]
    n = len(data["paired"].times)
    rows = []
    for k, clock in (("cpu", "CPU"), ("wall", "Elapsed")):
        for key, solver in (("stock", "Astropy"), ("rust", "Rastropy")):
            t = shares[k][key]
            rows.append(
                f"| {clock} | {solver} | {t['prepare']:.2%} | {t['fit']:.2%} | {t['finish']:.2%} |"
            )
    return f"""# Which part of the WISE search became faster?

The [measured run]({REPO}/actions/runs/{publication["run"]}) used
one logical CPU on an {h["host"]["model"]} on Linux x86-64. It compared
Astropy {reference} with the
[public Rastropy preview]({REPO}/releases/tag/{study.calendar.TAG})
on Python {python} and NumPy {numpy}.
[Measurement code]({REPO}/tree/{publication["revision"]}/docs/benchmarks/infrared_alerts) ·
[Design](METHOD.md#verify-and-measure-the-same-work) · [Recovery](REPORT.md)

![Median CPU costs for the full experiment and just the fits](timing.svg)

We started with **{n:,} prepared visits**. For each of {sample["patterns"]:,}
field visits with baseline coverage we generated seven changes.
We counted {sample["samples_count"]:,} light curves including the
unaltered hosts and fields. Fitting used the same two bands in both
implementations. We kept the original two-visit candidates, reviewed
isolated peaks and counted recoveries across all start dates. Reading
the archive, comparing answers, checking catalog dates, resampling
and plotting are outside the clock. The timing covers the single-visit
study only. It excludes the earlier study of pulses spanning multiple visits.

## What matched?

In separate untimed processes, dispatch tracing verified
**{sample["fits"]:,} calls to the Rust solver and no fallbacks**. The
two archives were byte-identical, including {sample["counts"][0]:,}
block edges. Every measured process matched the Astropy fingerprints
of the inputs, fits, baselines, decisions and recovery counts.
The [saved fits](evidence/stock.json.xz) also match the earlier
local replay. This is an empirical check for these data and builds.

## Timing and repeatability

{paired_tables(data["costs"])}
The [decision rule](../record_checks.py) for faster requires a
paired ratio above 1.05 with its lower limit above 1, in addition
to stable repeats. The two repeat processes in each round serve as
controls. They do not double the number of independent rounds.
The intervals describe repeatability on one host.

## Where does the remaining time go?

| Clock | Library | Prepare signals | Fit | Select and count |
|---|---|---:|---:|---:|
{chr(10).join(rows)}

Each percentage divides the sum of the corresponding stage times
by the sum of all eight primary runs for that library and clock.
Every run has three adjacent stages. These shares use totals because
medians do not generally add. With the Rust solver, the Python work
after fitting takes **{shares["cpu"]["rust"]["finish"]:.1%}** of CPU time.
It includes baseline estimation, peak selection and counting recoveries.
Accelerating fitting alone can no longer remove most of this cost.

[Raw run identifiers and hashes](record.json) · [Timing estimates](costs.json) ·
[Reproduction commands](README.md#verify-the-paired-experiment)
"""


def artifacts(data, doc):
    """Attach clock choices and all repeats to the existing offline recovery chart."""
    pinned = verify.publication()
    info = data["reference"]
    require(info["raw"] == records.RAW and info["archive"] == records.ARCHIVE, "local replay")
    require(pinned["files"]["stock.json.xz"] == info["archive"], "uploaded replay")
    require(len(data["visits"]) == 36 and len(data["costs"]) == 5, "timing records")
    shares = stages(data["visits"])
    doc.update(
        clocks=data["visits"], costs=data["costs"], shares=shares, fits=info["result"]["fits"]
    )
    return {
        "TIMING.md": report(data, pinned, shares),
        "timing.svg": graphic.timing(info["result"], data["costs"]),
        "timing-mobile.svg": graphic.timing(info["result"], data["costs"], True),
        "visits.csv": csv_text(data["visits"]),
        "costs.json": canonical(dict(costs=data["costs"], shares=shares)).decode() + "\n",
    }
