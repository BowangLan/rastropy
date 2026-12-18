"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from statistics import median

import numpy as np
from run import matched
from verify import CIRCLE, COMPOUND, JOB, REVISION, SCAN_JOB, SCANS, SIZES, read


def compare(values, control, current):
    base = next(iter(values))
    n = len(values[base])
    samples = np.random.default_rng(3172026).integers(n, size=(10000, n))

    def ratio(a, b):
        r = np.asarray(values[a]) / values[b]
        low, high = np.percentile(np.median(r[samples], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(r), low, high)))

    repeat = ratio(base, control)
    stable = 0.95 <= repeat[1] <= repeat[2] <= 1.05

    def decision(data):
        if not stable:
            return "Unstable"
        mid, lo, hi = data
        if mid > 1.05 and lo > 1:
            return "Faster"
        if mid < 0.95 and hi < 1:
            return "Slower"
        return "Inconclusive"

    speed = ratio(base, current)
    extra = ratio("previous", current) if "previous" in values else speed
    return dict(
        times=[median(v) / 1e9 for v in values.values()],
        control=repeat,
        stable=stable,
        stock=speed,
        extra=extra,
        decision=decision(speed),
        incremental=decision(extra),
    )


def visits():
    for i in range(8):
        records = read(f"slot{i}.json")["results"]
        yield {row["role"]: row for row in records if row["phase"] == "timed"}


def tutorial(clock=0):
    groups = list(visits())

    def elapsed(row, part):
        if part == "Energy slices":
            return sum(t[clock] for t in row["slices"])
        slots = {"Both estimators": (72, 105)}
        intervals = [row["times"][i] for i in slots[part]] if part in slots else row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Both estimators", "Energy slices")
    }


def scales(clock=0):
    for n in SIZES:
        timed = [
            {visit["arm"]: sum(t[clock] for t in visit["clocks"]) for visit in group}
            for group in read(f"scale-{n}.json")["rounds"][1:]
        ]
        yield (
            n,
            compare({k: [r[k] for r in timed] for k in "ABC"}, "B", "C"),
        )


def interval(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def table(title, rows):
    print(f"""### {title} seconds

|Task|Stock|Repeat|Prior|Regions|Stock / regions|Prior / regions|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|""")
    for task, row in rows:
        times = " | ".join(f"{v:.4f}" for v in row["times"])
        ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
        print(f"| {task} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")


def report():
    print(f"""# Region copies in the H.E.S.S. Crab spectrum analysis

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Stock and Repeat use Gammapy with Astropy. Prior adds the existing
Rastropy scopes including batched WStat. Regions adds
`accelerate_gammapy_regions()`. The 107 statements include both flux
estimators. All 41 energy slices are inside those estimators.

Each time is a median. Each ratio is a median of paired ratios with a
95% bootstrap interval. Control compares stock to its repeat. An unstable
control disqualifies speed claims for that row.

## Full tutorial and nested calls""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print()
        table(clock, tutorial(j).items())
    print("""
### Individual jobs

Each link includes four warmups and four timed visits. Times are elapsed
seconds for the full tutorial. Process peak RSS in MiB follows the same
arm order. The last two columns count the native copies of each region type.

| Job | CPU | Stock | Repeat | Prior | Regions | RSS | Circles | Compounds |
|---|---|---:|---:|---:|---:|---|---:|---:|""")
    for i, group in enumerate(visits()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        rows = [group[a] for a in matched.ARMS]
        times = " | ".join(f"{sum(t[0] for t in r['times']) / 1e9:.3f}" for r in rows)
        rss = " / ".join(f"{r['peak_kib'] / 1024:.1f}" for r in rows)
        routes = (CIRCLE, COMPOUND)
        counts = " | ".join(str(rows[-1]["calls"][k]) for k in routes)
        print(f"| [{i}](slot{i}.json) | {cpu} | {times} | {rss} | {counts} |")
    print(f"""
## Slicing 27 energy bins

[Scan revision](https://github.com/BowangLan/rastropy/tree/{SCANS}) ·
[Three public jobs](https://github.com/BowangLan/rastropy/actions/runs/{SCAN_JOB}) ·
[Input construction and controls](SCALING.md)

Larger sizes repeat the four original observations. Each size uses
six paired rounds on one host. Each scope runs once per sweep. The
process peak includes all three arms and validation.
""")
    for n in SIZES:
        info = read(f"scale-{n}.json")["info"]
        print(
            f"* [{n} spectra](scale-{n}.json) on {info['cpu']} "
            f"used {info['peak_kib'] / 1024:.1f} MiB."
        )
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print()
        print(f"""### {clock} seconds

|Spectra|Stock|Repeat|Regions|Stock / regions|Control|vs stock|
|---|---:|---:|---:|---|---|---|""")
        for n, row in scales(j):
            times = " | ".join(f"{v:.4f}" for v in row["times"])
            ratios = " | ".join(interval(row[k]) for k in ("stock", "control"))
            print(f"| {n} | {times} | {ratios} | {row['decision']} |")


if __name__ == "__main__":
    report()
