"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from statistics import median

import numpy as np
from run import matched
from verify import BLOCK, FAST, JOB, REUSE, REVISION, SCAN_JOB, SCANS, SIZES, read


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
        slots = {"Joint fit": (64,)}
        intervals = [row["times"][i] for i in slots[part]] if part in slots else row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Joint fit")
    }


def scales(clock=0):
    for n in SIZES:
        timed = [
            {visit["arm"]: visit["ns"][clock] for visit in triplet}
            for triplet in read(f"scale-{n}.json")["rounds"][1:]
        ]
        yield n, compare({arm: [r[arm] for r in timed] for arm in "ABC"}, "B", "C")


def interval(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def report():
    print(f"""# Four H.E.S.S. spectra in a joint fit

[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock runs use Gammapy with Astropy. Prior includes the batched
sensitivity, covariance, WStat and flux point scopes. Joint adds
`joint=True`. The full tutorial includes the joint fit. Times are medians.
Ratios use within-host pairs with 95% bootstrap intervals. An unstable
stock repeat disqualifies that comparison.
""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""## {clock} seconds

|Task|Stock|Repeat|Prior|Joint| Stock / joint | Prior / joint | Control | vs stock | vs prior |
|---|---:|---:|---:|---:|---|---|---|---|---|""")
        for name, row in tutorial(j).items():
            times = " | ".join(f"{v:.3f}" for v in row["times"])
            ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
            print(f"| {name} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")
        print()
    print("""## Individual jobs

Each link includes the four warmups and four timed processes.
Times are elapsed seconds for the complete tutorial. Peak RSS in MiB
follows the same arm order. Counts cover native WStat, shared integrals and covariance updates.

| Job | CPU | Stock | Repeat | Prior | Joint | RSS | WStat | Integral hits | Covariance updates |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|""")
    for i, group in enumerate(visits()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        rows = [group[a] for a in matched.ARMS]
        times = " | ".join(f"{sum(t[0] for t in r['times']) / 1e9:.3f}" for r in rows)
        rss = " / ".join(f"{r['peak_kib'] / 1024:.1f}" for r in rows)
        counts = " | ".join(str(rows[-1]["calls"][k]) for k in (FAST, REUSE, BLOCK))
        print(f"| [{i}](slot{i}.json) | {cpu} | {times} | {rss} | {counts} |")
    print(f"""
## Scanning 13 spectral indices

[Scan revision](https://github.com/BowangLan/rastropy/tree/{SCANS}) ·
[Three public jobs](https://github.com/BowangLan/rastropy/actions/runs/{SCAN_JOB}) ·
[Input construction and controls](SCALING.md)

Only the first size uses each real response once. The larger cases
repeat the same four inputs. Each size ran in a separate process with
six paired rounds. Peak RSS covers the entire process.
""")
    for j, clock in enumerate(("Elapsed", "Process CPU")):
        print(f"""### {clock} seconds

| Spectra | Stock | Repeat | Joint | Stock / joint | Control | Decision | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|""")
        for n, r in scales(j):
            rss = read(f"scale-{n}.json")["info"]["peak_kib"] / 1024
            times = " | ".join(f"{v:.4f}" for v in r["times"])
            print(
                f"| [{n}](scale-{n}.json) | {times} | {interval(r['stock'])} | "
                f"{interval(r['control'])} | {r['decision']} | {rss:.1f} |"
            )
        if j == 0:
            print()


if __name__ == "__main__":
    report()
