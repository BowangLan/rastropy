"""Summarize ZTF variability selection on the three recorded hosts."""

import json
from pathlib import Path
from statistics import median

import numpy as np

HERE = Path(__file__).resolve().parent
TIERS = {"medium": 22781, "large": 128610, "super": 899259}
ARMS = ("stock", "control", "current", "packed")

JOB = "50244323328"
COMMIT = "3afb9ac8d63cbcdaa6ad85be42546717850dd7b7"


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def bins(mode, cpu=False, *, host="hosted"):
    data = read(host)["records"][mode][1:]
    clock = "cpu" if cpu else "wall"
    return compare({a: np.array([r["arms"][a][clock] for r in data]) for a in ARMS[:3]})


def summary(tier, region, cpu=False):
    records = read(tier)["records"][1:]
    times = {a: np.array([r["arms"][a]["ns"][region][int(cpu)] for r in records]) for a in ARMS}
    return compare(times)


def compare(times):
    n = len(times["stock"])
    idx = np.random.default_rng(3212026).integers(n, size=(10000, n))

    def interval(name):
        ratios = times["stock"] / times[name]
        low, high = np.percentile(np.median(ratios[idx], axis=1), [2.5, 97.5])
        return tuple(float(y) for y in (median(ratios), low, high))

    control = interval("control")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def decision(result):
        if not stable:
            return "Unstable repeat"
        ratio, low, _ = result
        return "Faster" if ratio > 1.05 and low > 1 else "Inconclusive"

    current = interval("current")
    return dict(
        ms={a: float(median(values)) / 1e6 for a, values in times.items()},
        control=control,
        stable=stable,
        current=current,
        packed=interval("packed") if "packed" in times else None,
        decision=decision(current),
        cleared=stable and current[1] >= 100,
    )


def interval(row):
    return "{:,.3f}× [{:,.3f}, {:,.3f}]".format(*row)


def timing(section, cpu=False):
    print(
        "| Size | Stock | Repeat | Rastropy | Packed | Stock / Rastropy | Stock / repeat | "
        "Stock / packed | Decision |"
    )
    print("|---|---:|---:|---:|---:|---|---|---|---|")
    for tier in TIERS:
        row = summary(tier, section, cpu)
        times = " | ".join(f"{row['ms'][a]:,.3f}" for a in ARMS)
        stats = " | ".join(interval(row[a]) for a in ("current", "control", "packed"))
        print(f"| {tier.title()} | {times} | {stats} | {row['decision']} |")


def report():
    print(f"""# ZTF variability measurements

[Measured revision](https://github.com/BowangLan/rastropy/tree/{COMMIT}) ·
[Three hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Timing plan](METHOD.md) · [State checks](PROOF.md)

Each link opens the complete record including the warmup.
Visits include rejected measurements retained as NaNs. Selected sources
have magnitude scatter of at least 0.1 after skipping those measurements.

| Size | Input sources | Grouped sources | Visits | NaNs | Longest series | Selected | Host |
|---|---:|---:|---:|---:|---:|---:|---|""")
    for tier, n in TIERS.items():
        doc = read(tier)
        data = doc["records"][0]["arms"]["stock"]["data"]
        values = " | ".join(
            f"{data[k]:,}" for k in ("sources", "visits", "missing", "longest", "retained")
        )
        print(f"| [{tier.title()}]({tier}.json) | {n:,} | {values} | {doc['host']['model']} |")
    print("""
Times are medians in milliseconds. Ratios are medians of twelve paired
ratios with 95% bootstrap intervals. An unstable stock repeat disqualifies
a comparison. Raw ratios remain visible for review. Decisions refer to
the original API inside a Rastropy scope. Packed uses another API and
includes sorting the reduced IDs in its callback time. Only wall times
are used for speedup claims.""")
    for key, name in (("total", "Parquet to ECSV"), ("callback", "Grouped standard deviation")):
        for cpu in (False, True):
            print(f"\n## {name} in {'CPU' if cpu else 'elapsed'} milliseconds\n")
            timing(key, cpu)
    print("""
## Where the elapsed time goes

Median elapsed milliseconds by stage. Setup includes scope entry. Output
includes selection and scope exit. Medians need not add up to the total.
Peak RSS is the highest process peak in the twelve timed visits.

| Size | Arm | Setup | Read and filter | Build and group | Scatter | Output | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|""")
    for tier in TIERS:
        for arm in ARMS:
            rows = [r["arms"][arm] for r in read(tier)["records"][1:]]
            clocks = [r["ns"] for r in rows]
            entry = median(
                c["total"][0] - sum(v[0] for k, v in c.items() if k != "total") for c in clocks
            )
            fields = [
                entry,
                *[median(c[k][0] for c in clocks) for k in ("read", "group", "callback", "write")],
            ]
            times = " | ".join(f"{v / 1e6:,.3f}" for v in fields)
            peak = max(r["peak_kib"] for r in rows) / 1024
            print(f"| {tier.title()} | {arm} | {times} | {peak:,.1f} |")

    print("""
## Kepler-69 time bins

[Hosted protocol](REPLICATION.md) · [Hosted clocks](hosted.json) ·
[Hosted runner](https://github.com/BowangLan/rastropy/actions/runs/50245875828) ·
[Local protocol](BINNING.md) · [Local clocks](bins.json) ·
[Time bin revision](https://github.com/BowangLan/rastropy/tree/2be789891210dc9db453a5315d5c5fb042ae4541)

One prepared flux column. Times in milliseconds include scope entry and exit around
the complete Astropy binning call. Both local comparisons had unstable
stock repeats. Hosted results come from a separate experiment. When all retained samples in a bin
are missing, the original helper runs on that bin.

| Input | Clock | Stock | Repeat | Rastropy | Stock / Rastropy | Stock / repeat | Decision |
|---|---|---:|---:|---:|---|---|---|""")
    for host, label in (("hosted", "Hosted"), ("bins", "Local")):
        for name, mode in (("Finite times", "finite_times"), ("Quality zero", "quality_zero")):
            for cpu, clock in enumerate(("Elapsed", "CPU")):
                row = bins(mode, cpu, host=host)
                times = " | ".join(f"{row['ms'][k]:,.3f}" for k in ARMS[:3])
                print(
                    f"| {label} · {name} | {clock} | {times} | {interval(row['current'])} | "
                    f"{interval(row['control'])} | {row['decision']} |"
                )


if __name__ == "__main__":
    report()
