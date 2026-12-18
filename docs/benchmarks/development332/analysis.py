"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from statistics import median

import numpy as np
from run import matched
from verify import JOB, KINDS, PREFIX, REVISION, read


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
        slots = {"Both comparisons": (102, 107), "27 bins": (102,), "14 bins": (107,)}
        intervals = [row["times"][i] for i in slots[part]] if part in slots else row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Both comparisons", "27 bins", "14 bins")
    }


def interval(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def report():
    print(f"""# H.E.S.S. spectra and flux fitting

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock arms run Gammapy with Astropy. Prior includes the batched sensitivity,
shared covariance and WStat scopes. Flux adds `flux_points=True`. The last two
rows each fit the same data three ways and draw a figure. Their sum is included
in the full tutorial. Times are medians. Ratios use within-host pairs with
95% bootstrap intervals. A noisy stock repeat disqualifies that comparison.
""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {clock} seconds

| Task | Stock | Repeat | Prior | Flux | Stock / flux | Prior / flux | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|""")
        for name, row in tutorial(j).items():
            times = " | ".join(f"{v:.3f}" for v in row["times"])
            ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
            print(f"| {name} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")
        print()
    print("""## Individual jobs

Each link includes the four warmups and four timed processes.
Times are elapsed seconds for the complete tutorial. Peak RSS in MiB
follows the same arm order. Counts are Rust evaluations in the flux arm.

| Job | CPU | Stock | Repeat | Prior | Flux | RSS | Chi² | Profile | Distrib |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|""")
    for i, group in enumerate(visits()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        rows = [group[a] for a in matched.ARMS]
        times = " | ".join(f"{sum(t[0] for t in r['times']) / 1e9:.3f}" for r in rows)
        rss = " / ".join(f"{r['peak_kib'] / 1024:.1f}" for r in rows)
        counts = " | ".join(str(rows[-1]["calls"][PREFIX + "rust|" + k]) for k in KINDS)
        print(f"| [{i}](slot{i}.json) | {cpu} | {times} | {rss} | {counts} |")


if __name__ == "__main__":
    report()
