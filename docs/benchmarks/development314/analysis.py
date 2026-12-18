"""Recompute paired comparisons from the public raw clocks."""

from statistics import median

import numpy as np
from run import ARMS, ORDERS
from scaling import SIZES
from verify import JOB, REVISION, read

REGIONS = {
    "Full tutorial": tuple(range(109)),
    "Both flux estimates": (72, 105),
    "Other statements and scope": tuple(i for i in range(109) if i not in (72, 105)),
}


def compare(values, extra):
    n = len(values["stock"])
    idx = np.random.default_rng(3142026).integers(n, size=(10000, n))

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


def scale(filename="scaling.json"):
    cases = read(filename)["records"]
    return {
        tier: compare(
            {
                arm: [v["arms"][arm]["wall"] / count for v in cases[tier][1:]]
                for arm in ("stock", "control", "numpy", "current")
            },
            "numpy",
        )
        for tier, (_, count) in SIZES.items()
    }


def interval(value):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*value)


def table(rows, extra="previous", factor=1):
    label = "Sensitivity" if extra == "previous" else "NumPy"
    print(
        f"| Case | Stock | Repeat | {label} | Both scopes | Stock / both | {label} / both | "
        f"Stock / repeat | vs stock | vs {label} |"
        if extra == "previous"
        else "| Case | Stock | Repeat | NumPy | Scoped | Stock / scoped | NumPy / scoped | "
        "Stock / repeat | vs stock | vs NumPy |"
    )
    print("|---|---:|---:|---:|---:|---|---|---|---|---|")
    for title, val in rows.items():
        times = " | ".join(
            f"{factor * val['seconds'][arm]:,.3f}" for arm in ("stock", "control", extra, "current")
        )
        ratios = " | ".join(interval(val[key]) for key in ("stock", "extra", "control"))
        print(f"| {title} | {times} | {ratios} | {val['decision']} | {val['incremental']} |")


def report():
    print(f"""# H.E.S.S. Crab tutorial and covariance scaling

[Measured source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Sensitivity uses the
existing ON/OFF search optimization. The last configuration adds covariance
operations on the same wheel. Times are medians. Ratios use the median
of within-runner ratios with paired 95% bootstrap intervals. Hosts vary.

## Elapsed seconds
""")
    table(tutorial())
    print("\n## Process CPU seconds\n")
    table(tutorial(1))
    print("""
## Individual timed visits

Full elapsed seconds and peak RSS in MiB. Each link includes the warmup
and all timed records from one job. Peak memory covers the entire process.

| Job | CPU | Stock | Repeat | Sensitivity | Both | Peak RSS in the same order | Reads | Writes |
|---|---|---:|---:|---:|---:|---|---:|---:|""")
    for i, group in enumerate(timed()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        seconds = " | ".join(f"{sum(t[0] for t in group[a]['times']) / 1e9:.3f}" for a in ARMS)
        memory = " / ".join(f"{group[a]['peak_kib'] / 1024:.1f}" for a in ARMS)
        routes = " | ".join(
            f"{group['current']['calls'][f'gammapy.Covariance.{op}_subcovariance|rust|']:,}"
            for op in ("get", "set")
        )
        print(f"| [{i}](slot{i}.json) | {cpu} | {seconds} | {memory} | {routes} |")
    print("""
## Repeated covariance blocks

[Construction and corrected zero check](SCALING.md) · [Hosted repeat protocol](HOSTED.md)

Median microseconds per read, variance change and write cycle over
12 paired rounds per host. Scoped uses covariance alone.
NumPy starts with prepared indices and omits the model objects.
These constructed matrices contribute no additional project votes.
""")
    for title, filename in (("Local", "scaling.json"), ("Hosted", "hosted.json")):
        host = read(filename)["host"]
        print(f"### [{title} records]({filename}) on {host['model']}\n")
        table(scale(filename), "numpy", 1e6)
        if title == "Local":
            print()


if __name__ == "__main__":
    report()
