"""Expose primary totals, per-star results, repeat checks and every machine."""

from docs.benchmarks.bls_complete import allocations, analysis, graphic, study, verify
from docs.benchmarks.development275.schedule import require

TITLE = {
    "initial": "Original allocation",
    "six": "Separate six-system follow-up",
    "combined": "Combined sample",
}
CLOCKS = {"cpu": "CPU", "wall": "Elapsed"}


def interval(values):
    return f"{values[0]:.4f} ({values[1]:.4f}–{values[2]:.4f})"


def outcome(result):
    text = result["decision"]
    if result["ratio"] is not None:
        text += " · " + interval(result["ratio"])
    return text


def labels(metrics, machines):
    for key, sample in metrics["groups"].items():
        yield key, TITLE[key], sample
    for job, sample in metrics["jobs"].items():
        machine = next(m for m in machines if m["shard"] == int(job) and m["hardware"]["eligible"])
        name = machine["hardware"]["models"][0]
        yield "job" + job, f"Job {job} · {name}", sample


def section(name, sample):
    rows = [
        f"## {name}",
        "",
        f"{len(sample['stars'])} systems · {sample['observations']} visits",
        "",
        "| Search | CPU min | Elapsed min | Peak MiB |",
        "|---|---:|---:|---:|",
    ]
    for k, row in sample["settings"].items():
        counts = []
        for key in analysis.CLOCKS:
            counts.append(" / ".join(f"{row[key]['totals'][a] / 60e9:.3f}" for a in study.ARMS))
        counts.append(" / ".join(f"{row['kib'][a] / 1024:.1f}" for a in study.ARMS))
        rows.append(f"| {graphic.NAMES[k]} | " + " | ".join(counts) + " |")
    for clock, title in CLOCKS.items():
        rows.extend(
            [
                "",
                f"### {title} ratios",
                "",
                "| Search | Estimate | AVX2 ÷ AVX-512 | AVX2 repeat | AVX-512 repeat |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for k, row in sample["settings"].items():
            for key, kind in (("sum", "Totals"), ("median", "Median")):
                result = row[clock][key]
                a, b = (interval(v) for v in result["controls"])
                rows.append(f"| {graphic.NAMES[k]} | {kind} | {outcome(result)} | {a} | {b} |")
    return "\n".join(rows)


def enrollment(machines):
    rows = [
        "| Job | CPU | Systems | Visits | Native tests | Journal |",
        "|---|---|---:|---:|---:|---|",
    ]
    entries = verify.inventory() + allocations.inventory()
    for i, (m, raw) in enumerate(zip(machines, entries, strict=True)):
        name = f"host{i}" if i < 5 else f"six{i - 4}"
        job = f"https://github.com/BowangLan/rastropy/actions/runs/{raw['run']}/job/{raw['job']}"
        cpu = m["hardware"]["models"][0]
        visits = m.get("visits", [])
        stars = len({v["index"] for v in visits})
        log = f"[raw visits](evidence/{name}/journal.jsonl)" if visits else "unsupported"
        hardware = f"[{cpu}](evidence/{name}/hardware.json)"
        rows.append(
            f"| [{name}]({job}) | {hardware} | {stars} | {len(visits)} | "
            f"{m.get('tests', '—')} | {log} |"
        )
    return "\n".join(rows)


def page(metrics, machines, counts):
    groups = metrics["groups"]
    require(list(groups) == ["initial", "six", "combined"], "all three comparisons")
    counts_line = ", ".join(f"{graphic.NAMES[k]} {counts['maxima'][k]}" for k in study.SETTINGS)
    results = "\n\n".join(section(title, sample) for _, title, sample in labels(metrics, machines))
    decisions = "\n".join(
        f"| {graphic.NAMES[k]} | {outcome(groups['combined']['settings'][k]['cpu']['sum'])} "
        f"| {'Eligible' if ok else 'Hold'} |"
        for k, ok in metrics["candidates"].items()
    )
    return f"""# Complete period grids, two Rust builds

[Read the results](README.md) · [Study design](METHOD.md) ·
[Additional job](SIX.md) · [Raw visit times](visits.csv) ·
[Estimates and controls](estimates.json)

## Which machines contributed?

{enrollment(machines)}

Job 4 of the original run lacked AVX-512F. The original result therefore
covers 27 systems. The six unmeasured systems ran in a separate job,
with the same build inputs, source revision, settings and order.
The 33-system result combines the two allocations. No measured system
was replaced. Each visit reads one system, builds both grids, fits
both bands and selects the first peaks and their masks on one CPU.
Elapsed time adds the individual intervals across hosts.

All four arms matched the original Astropy results for every setting.
The archived arrays use SHA-256 commitments. Replaying the tied peaks
checks their numerical values, order and selected detections. The
number of maxima across both bands varies by score and weight.
{counts_line}.

## How to read the tables

All times and peak memory appear in the same order, **AVX2 / AVX2
repeat / AVX-512 / AVX-512 repeat**. Memory is the highest process
peak, including setup and validation. CPU and elapsed clocks exclude
those stages. Every row includes the same stars on both sides.

The **totals** ratio divides the two primary sums. The **median**
treats each star's ratio equally. Numbers in parentheses give
95% intervals from 10,000 paired resamples of stars within job.
For each estimator, both primary-to-repeat intervals must stay in
0.95–1.05. The [decision rule](METHOD.md#decision-rule) also requires
a speedup above 1.05 with a lower bound above 1. The combined
four-setting total is descriptive. The intervals describe these
stars on these particular hosts. They do not measure host variation
or predict survey-wide performance.

{results}

## Which settings qualify for a dispatch check?

| Search | Combined CPU ratio of totals | Next test |
|---|---:|---|
{decisions}

A qualifying setting still requires a dispatch test on supported hardware.
Search settings are scientific choices. The implementation should never
change the objective, the weights or the width rule to reach a speed target.
""".encode()
