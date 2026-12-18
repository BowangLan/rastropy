"""Recompute paired comparisons from the public raw clocks."""

from statistics import median

import numpy as np
from run import ARMS, ORDERS
from scaling import SIZES
from verify import DELEGATED, HOSTED_REVISION, JOB, NATIVE, ORIGINAL, REVISION, SHARED, read

REGIONS = {
    "Full tutorial": tuple(range(109)),
    "Both flux estimates": (72, 105),
    "Other statements and scope": tuple(i for i in range(109) if i not in (72, 105)),
}


def compare(values, extra):
    n = len(values["stock"])
    idx = np.random.default_rng(3172026).integers(n, size=(10000, n))

    def summary(a, b):
        ratios = np.array(values[a]) / values[b]
        low, high = np.percentile(np.median(ratios[idx], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(ratios), low, high)))

    control = summary("stock", "control")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def classify(data):
        ratio, low, high = data
        if not stable:
            return "Unstable control"
        if ratio > 1.05 and low > 1:
            return "Faster"
        if ratio < 0.95 and high < 1:
            return "Slower"
        return "Inconclusive"

    speed = summary("stock", "current")
    gain = summary(extra, "current")
    return dict(
        seconds={k: median(v) / 1e9 for k, v in values.items()},
        stock=speed,
        extra=gain,
        control=control,
        stable=stable,
        decision=classify(speed),
        incremental=classify(gain),
    )


def timed():
    return [
        {row["role"]: row for row in read(f"slot{i}.json")["results"] if row["phase"] == "timed"}
        for i in range(len(ORDERS))
    ]


def tutorial(clock=0):
    rows = timed()
    result = {}
    for title, blocks in REGIONS.items():
        times = {
            arm: [sum(visit[arm]["times"][j][clock] for j in blocks) for visit in rows]
            for arm in ARMS
        }
        result[title] = compare(times, "previous")
    return result


def scale(clock="wall"):
    cases = read("hosted.json")["records"]
    return {
        tier: compare(
            {
                arm: [v["arms"][arm][clock] for v in cases[tier][1:]]
                for arm in ("stock", "control", "previous", "current")
            },
            "previous",
        )
        for tier in SIZES
    }


def interval(value):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*value)


def table(rows, factor=1):
    label = "Prior"
    print(
        f"| Case | Stock | Repeat | {label} | Rastropy | Stock / Rastropy | {label} / Rastropy | "
        f"Stock / repeat | vs stock | vs {label} |"
    )
    print("|---|---:|---:|---:|---:|---|---|---|---|---|")
    for title, val in rows.items():
        times = " | ".join(
            f"{factor * val['seconds'][arm]:,.3f}"
            for arm in ("stock", "control", "previous", "current")
        )
        ratios = " | ".join(interval(val[key]) for key in ("stock", "extra", "control"))
        print(f"| {title} | {times} | {ratios} | {val['decision']} | {val['incremental']} |")


def report():
    print(f"""# H.E.S.S. Crab tutorial and normalization scans

[Measured source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Prior uses the sensitivity and
covariance scopes plus WStat. Rastropy adds shared model lookup on the same wheel.
Times are medians. Ratios use the median
of within-runner ratios with paired 95% bootstrap intervals. Hosts vary.

## Elapsed seconds
""")
    table(tutorial())
    print("\n## Process CPU seconds\n")
    table(tutorial(1))
    print("""
## Individual timed visits

Full elapsed seconds and peak RSS in MiB. Each link includes the warmup
and all timed records from one job. Peak RSS covers the entire process in the same order.
The last four columns count native and delegated WStat calls and shared
and delegated model reads with the new scopes.

| Job | CPU | Stock | Repeat | Prior | Rastropy | MiB | WStat | Ref | Shared | Other |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|""")
    for i, group in enumerate(timed()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        seconds = " | ".join(f"{sum(t[0] for t in group[a]['times']) / 1e9:.3f}" for a in ARMS)
        memory = " / ".join(f"{group[a]['peak_kib'] / 1024:.1f}" for a in ARMS)
        routes = " | ".join(
            f"{group['current']['calls'][op]:,}" for op in (NATIVE, ORIGINAL, SHARED, DELEGATED)
        )
        print(f"| [{i}](slot{i}.json) | {cpu} | {seconds} | {memory} | {routes} |")
    model = read("hosted.json")["host"]["model"]
    print(f"""
## Scaling on tiled spectra

[Construction](SCALING.md) · [All records](hosted.json) ·
[Measured source](https://github.com/BowangLan/rastropy/tree/{HOSTED_REVISION}) ·
[Runner](https://github.com/BowangLan/rastropy/actions/runs/50240677545)

Twelve paired rounds on one {model}. Each spectrum cycles the same six
observed bins. Prior enables covariance blocks. Rastropy adds shared model
lookup. Both also use WStat acceleration during the profile. These synthetic
tests add no project votes.""")
    for clock, title in (
        ("lookup", "128 Datasets.models reads"),
        ("wall", "Fit.stat_profile with 12 trial normalizations"),
    ):
        for metric, label in (
            (clock, "elapsed"),
            ("lookup_cpu" if clock == "lookup" else "cpu", "CPU"),
        ):
            print(f"\n### {title} in {label} milliseconds\n")
            results = scale(metric)
            rows = {
                f"{count} spectra · {count * n:,} bins": results[k]
                for k, (count, n) in SIZES.items()
            }
            table(rows, factor=1000)


if __name__ == "__main__":
    report()
