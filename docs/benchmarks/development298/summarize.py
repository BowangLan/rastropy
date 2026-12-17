"""Generate the report from verified archives or a fresh collection of task folders."""

import argparse
from pathlib import Path
from statistics import median

from audit import PAIRS, TITLES, cross_run, load, prior, series
from protocol import ARMS, BEFORE


def table(names, rows):
    print("\n| " + " | ".join(names) + " |")
    print("|---|" + "---:|" * (len(names) - 1))
    for row in rows:
        print("| " + " | ".join(map(str, row)) + " |")


def resources(doc):
    for arm in ARMS:
        visits = [r["entries"][arm] for r in doc["rounds"]]
        cpu = median(v["cpu"] for v in visits[1:]) / 1e9
        rss = max(v["rss"] for v in visits) / 1024
        yield f"{cpu:.4f} ({rss:.1f})"


def scheduling(doc):
    visits = [r["entries"] for r in doc["rounds"][1:]]
    for arm in ARMS:
        fraction = median(r[arm]["cpu"] / r[arm]["wall"] for r in visits)
        yield f"{fraction:.4f}"
    for arm in ("stock", "previous"):
        ratio = median(r[arm]["cpu"] / r["serial"]["cpu"] for r in visits)
        yield f"{ratio:.4f}×"


def budget(doc):
    target, outside, inner = [], [], []
    for r in doc["rounds"][1:]:
        target.append(r["entries"]["stock"]["wall"] / 1e8)
        v = r["entries"]["serial"]
        inner.append(v["phases"][1] / 1e6)
        outside.append((v["wall"] - v["phases"][1]) / 1e6)
    left = [a - b for a, b in zip(target, outside, strict=True)]
    return [*(f"{median(x):.3f}" for x in (target, outside, inner, left)), sum(a < 0 for a in left)]


def report(jobs, archived):
    revision = next(iter(jobs.values()))["host"]["revision"]
    print(f"""# Shared grids and ordered densities

Current build `{revision}`. Previous build `{BEFORE}`.
Each job alternated five configurations in ten paired rounds after a
separate audit. Stock and control run the unmodified packages. Previous
and serial run the same ensemble scope on one CPU with the old and
current builds respectively. Parallel runs the current build on several CPUs.

The first table for each boundary gives median elapsed seconds. Ratios
are medians of within-round ratios with 95% percentile intervals from
10,000 paired resamples. Comparisons with an unstable stock/control
interval are inconclusive at that boundary. Only stock / serial for
the complete notebook can qualify for the project vote. See the
[protocol](METHOD.md) for exclusions and decision thresholds.""")
    rows = series(jobs)
    names = ["Task", *map(str.title, ARMS)]
    for phase, title, note in [
        (
            "complete",
            "Complete workflow",
            "Includes scope setup and exit, simulation and rendering or file parsing.",
        ),
        (
            "inner",
            "Sampling or scan after parsing",
            "Notebook sampling cell or scan after parsing, including scan scope exit.",
        ),
    ]:
        print(f"\n## {title}\n\n{note}")
        selected = [r for r in rows if r["phase"] == phase]
        table(names, ([r["title"], *(f"{r['seconds'][a]:.5f}" for a in ARMS)] for r in selected))
        table(
            ["Task", "Comparison", "Speedup [95% interval]", "Assessment"],
            (
                [
                    r["title"],
                    f"{a} / {b}",
                    f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]",
                    p["decision"],
                ]
                for r in selected
                for (a, b), p in zip(PAIRS, r["pairs"], strict=True)
            ),
        )
    print("""
## Resources

Median CPU seconds summed over all threads during the full workflow.
Parentheses give maximum process RSS in MiB including setup and audit.""")
    table(names, ([TITLES[t], *resources(d)] for t, d in jobs.items()))
    print("""
The five configuration columns below show median process CPU time
divided by elapsed time. A low fraction can indicate waiting or CPU
contention. Multiple threads can give ratios above one. The last two
columns compare paired process CPU times on one CPU. These diagnostics
do not enter the elapsed-time decision.""")
    table(
        [*names, "Stock / serial CPU", "Previous / serial CPU"],
        ([TITLES[t], *scheduling(d)] for t, d in jobs.items()),
    )
    print("""
Width is the number of simultaneous density queries the current
build supports on the job host. Short chunks and extreme tails can
still use the scalar implementation.""")
    table(
        ["Task", "CPU model", "Single CPU", "Parallel CPUs", "Width"],
        (
            [
                TITLES[t],
                d["host"]["model"],
                d["group"][0],
                ", ".join(map(str, d["group"])),
                d["lanes"],
            ]
            for t, d in jobs.items()
        ),
    )
    print("""
## How much time is available for the inner stage?

For each round subtract the serial time outside the inner clock from
1% of stock elapsed time. A negative remainder means that even a free
inner stage would miss 100× if the other stages stayed fixed.
Columns give separate medians in milliseconds and the count of negative
remainders across ten rounds.""")
    table(
        ["Task", "Target", "Outside", "Inner", "Remaining", "Negative / 10"],
        ([TITLES[t], *budget(d)] for t, d in jobs.items()),
    )
    if any(t != "notebook" for t in jobs):
        print("""
## Independent numerical check

Maximum absolute differences from [separate integration and extended
precision summation](../development297/science.py) over the 32 proposals
per chain. Each job also requires exact agreement between all five
configurations on the recorded observations.""")
        table(
            ["Lens", "Hubble constant", "Log density"],
            (
                [
                    TITLES[t],
                    *(f"{x:.6g}" for x in prior.scientific(t, d["rounds"][0]["entries"]["stock"])),
                ]
                for t, d in jobs.items()
                if t != "notebook"
            ),
        )
    if archived:
        print("""
## Stock observations across hosted runs

Compare the two unmodified stock audits from this and the
[previous experiment](../development297/README.md). The table
counts changed log probabilities, the maximum separation in
binary64 steps and the largest absolute difference. These comparisons
span separate jobs. The within-job equality checks remain exact.""")
        table(
            ["Task", "Changed", "Steps", "Absolute"],
            ([TITLES[t], *cross_run(t, d)] for t, d in jobs.items()),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fresh", type=Path, help="Parent of one or more completed task directories")
    folder = cli.parse_args().fresh
    report(load(folder), folder is None)
