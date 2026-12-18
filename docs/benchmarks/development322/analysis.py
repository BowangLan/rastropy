"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from statistics import median

import numpy as np
from run import GRID, matched
from scaling import SIZES
from verify import JOB, REF, REVISION, SCALE_JOB, SCALE_REVISION, SIG, read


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
        if part == "41 sensitivity searches":
            intervals = row["searches"]
        elif part == "Both flux estimates":
            intervals = [row["times"][i] for i in (72, 105)]
        else:
            intervals = row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Both flux estimates", "41 sensitivity searches")
    }


def scaling(clock=0):
    result = {}
    for tier in SIZES:
        runs = read(f"scale-{tier}.json")["records"][1:]
        result[tier] = compare(
            {arm: [r["samples"][arm][clock] for r in runs] for arm in "ABC"}, "B", "C"
        )
    return result


def interval(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def report():
    print(f"""# H.E.S.S. spectra and sensitivity searches

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock arms run the original packages. Prior uses sensitivity, shared
covariance and WStat acceleration. Grid also batches sensitivity trials.
Each row includes the rows below it within that table. Each time is a
median. Ratios use within-host pairs with 95% bootstrap intervals.
Control is Stock / Repeat. The final columns compare Grid with stock (A)
and Prior (C).
A noisy stock repeat disqualifies that comparison.
""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {clock} seconds

| Task | Stock | Repeat | Prior | Grid | Stock / grid | Prior / grid | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|""")
        for name, row in tutorial(j).items():
            times = " | ".join(f"{v:.3f}" for v in row["times"])
            ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
            print(f"| {name} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")
        print()
    print("""## Individual jobs

Each link includes the four warmups and four timed processes.
The first four numbers are elapsed seconds for the complete tutorial.
Peak process RSS in MiB follows the same order. The final columns count
grid, scalar Rust and reference evaluations in the timed Grid process.

| Job | CPU | Stock | Repeat | Prior | Grid | MiB | Batch | Scalar | Reference |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|""")
    for i, group in enumerate(visits()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        rows = [group[a] for a in matched.ARMS]
        times = " | ".join(f"{sum(t[0] for t in r['times']) / 1e9:.3f}" for r in rows)
        rss = " / ".join(f"{r['peak_kib'] / 1024:.1f}" for r in rows)
        counts = " | ".join(f"{rows[-1]['calls'][k]:,}" for k in (GRID, SIG, REF))
        print(f"| [{i}](slot{i}.json) | {cpu} | {times} | {rss} | {counts} |")
    print(f"""
## Scaling on synthetic data

[Streamed revision](https://github.com/BowangLan/rastropy/tree/{SCALE_REVISION}) ·
[Four hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{SCALE_JOB}) ·
[Construction and controls](SCALING.md)

Each job repeats six measured bins. Each comparison starts with the same
packed response. Scalar already uses Rastropy's single-trial Rust kernel.
This experiment excludes model setup and solving. Each row uses six
paired rounds after a warmup. Ratios remain visible for noisy controls.
""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""### {clock} milliseconds

| Spectra × bins | Scalar | Repeat | Grid | Scalar / grid | Scalar / repeat | Verdict | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|""")
        for tier, row in scaling(j).items():
            n, m = SIZES[tier]
            times = " | ".join(f"{1000 * v:,.3f}" for v in row["times"])
            ratios = " | ".join(interval(row[k]) for k in ("stock", "control"))
            peak = read(f"scale-{tier}.json")["peak_kib"] / 1024
            print(
                f"| [{n:,} × {m:,}](scale-{tier}.json) | {times} | {ratios} | "
                f"{row['decision']} | {peak:.1f} |"
            )
        if j == 0:
            print()


if __name__ == "__main__":
    report()
