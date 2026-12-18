"""Recompute paired comparisons from the public raw clocks."""

from statistics import median

import numpy as np
from run import ARMS, ORDERS
from scaling import SIZES
from verify import JOB, NATIVE, ORIGINAL, REVISION, read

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


def scale():
    cases = read("hosted.json")["records"]
    return {
        tier: compare(
            {
                arm: [v["arms"][arm]["wall"] for v in cases[tier][1:]]
                for arm in ("stock", "control", "direct", "current")
            },
            "direct",
        )
        for tier in SIZES
    }


def interval(value):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*value)


def table(rows, extra="previous", factor=1):
    label = "Prior" if extra == "previous" else "Direct"
    print(
        f"| Case | Stock | Repeat | {label} | Rastropy | Stock / Rastropy | {label} / Rastropy | "
        f"Stock / repeat | vs stock | vs {label} |"
    )
    print("|---|---:|---:|---:|---:|---|---|---|---|---|")
    for title, val in rows.items():
        times = " | ".join(
            f"{factor * val['seconds'][arm]:,.3f}" for arm in ("stock", "control", extra, "current")
        )
        ratios = " | ".join(interval(val[key]) for key in ("stock", "extra", "control"))
        print(f"| {title} | {times} | {ratios} | {val['decision']} | {val['incremental']} |")


def report():
    print(f"""# H.E.S.S. Crab tutorial and normalization scans

[Measured source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Prior uses the sensitivity and
covariance scopes. Rastropy adds the WStat fit scope on the same wheel.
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
and all timed records from one job. Peak memory covers the entire process.

| Job | CPU | Stock | Repeat | Prior | Rastropy | Peak RSS (same order) | WStat Rust | WStat stock |
|---|---|---:|---:|---:|---:|---|---:|---:|""")
    for i, group in enumerate(timed()):
        cpu = read(f"slot{i}.json")["info"]["cpu"]
        seconds = " | ".join(f"{sum(t[0] for t in group[a]['times']) / 1e9:.3f}" for a in ARMS)
        memory = " / ".join(f"{group[a]['peak_kib'] / 1024:.1f}" for a in ARMS)
        routes = " | ".join(f"{group['current']['calls'][op]:,}" for op in (NATIVE, ORIGINAL))
        print(f"| [{i}](slot{i}.json) | {cpu} | {seconds} | {memory} | {routes} |")
    model = read("hosted.json")["host"]["model"]
    print(f"""
## Time per complete scan in milliseconds

[Construction](SCALING.md) · [All records](hosted.json) ·
[Runner](https://github.com/BowangLan/rastropy/actions/runs/50229507453)

Twelve paired rounds on one {model}. Each scan uses 12 normalizations.
Stock, repeat and Rastropy run `Fit.stat_profile`. Only the fit scope
is active. Direct calls Gammapy's `wstat` on ready arrays, omitting the
model, parameter and cache updates. Only the first six bins are observed.
Larger arrays cycle those values. These tests add no project votes.
""")
    rows = {f"{SIZES[k]:,} bins": v for k, v in scale().items()}
    table(rows, "direct", 1000)


if __name__ == "__main__":
    report()
