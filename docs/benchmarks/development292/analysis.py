"""Paired wall and process-time estimates for complete H.E.S.S. tutorial runs."""

import json
import sys
from statistics import median

import numpy as np
from run import ARMS, HERE, ORDERS
from verify import FIRST_RUN, RUN, load, validate

# Index zero is scope entry and index 108 is exit.
MODES = {
    "All 107 statements": tuple(range(109)),
    "Both flux estimates": (72, 105),
    "Original energy bins": (72,),
    "Regrouped energy bins": (105,),
    "Remaining work": tuple(i for i in range(109) if i not in (72, 105)),
}


def paired(values):
    ratios = np.array(values["stock"]) / np.array(values["current"])
    controls = np.array(values["stock"]) / np.array(values["control"])
    result = compare(ratios, controls)
    result["seconds"] = {k: median(v) / 1e9 for k, v in values.items()}
    result["rows"] = {k: [x / 1e9 for x in v] for k, v in values.items()}
    return result


def compare(ratios, controls):
    n = len(ratios)
    samples = np.random.default_rng(2922026).integers(0, n, (10000, n))

    def stats(x):
        low, high = np.percentile(np.median(x[samples], axis=1), [2.5, 97.5])
        return [float(np.median(x)), float(low), float(high)]

    ratio, lo, hi = stats(ratios)
    control = stats(controls)
    stable = control[1] >= 0.95 and control[2] <= 1.05
    label = "Inconclusive"
    if not stable:
        label = "Unstable control"
    elif ratio > 1.05 and lo > 1:
        label = "Faster"
    elif ratio < 0.95 and hi < 1:
        label = "Slower"
    return dict(
        speed=[ratio, lo, hi],
        control=control,
        stable=stable,
        status=label,
    )


def batches():
    """Each host contributes one paired ratio per size."""
    results = []
    for name in ("medium", "large", "super"):
        hosts = []
        for i in range(6):
            batch = load(HERE / f"batch{i}.json")["tiers"][name]
            hosts.append(
                paired({k: [r["samples"][k][0] for r in batch["rounds"][1:]] for k in ARMS})
            )
        result = compare(*(np.array([x[k][0] for x in hosts]) for k in ("speed", "control")))
        result["us"] = {
            k: median(x["seconds"][k] for x in hosts) * 1e6 / batch["calls"] for k in ARMS
        }
        result["bins"] = batch["rows"] * batch["width"]
        results.append(result)
    return results


def summarize(records):
    result = []
    for name, blocks in MODES.items():
        stats = {}
        for i, clock in enumerate(("wall", "cpu")):
            values = {r: [] for r in ARMS}
            for arms in records:
                for role, obs in arms.items():
                    values[role].append(sum(obs["times"][j][i] for j in blocks))
            stats[clock] = paired(values)
        result.append(dict(name=name, **stats))
    return result


def interval(x):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*x)


def read(prefix=""):
    records = []
    for slot in range(6):
        doc = load(HERE / f"{prefix}slot{slot}.json")
        validate(doc, slot)
        records.append({r["role"]: r for r in doc["results"] if r["phase"] == "timed"})
    return records


def report(records, summary, prefix):
    print("# H.E.S.S. Crab spectral analysis\n")
    print(
        "[Six paired rounds](https://github.com/BowangLan/rastropy/actions/runs/"
        f"{FIRST_RUN if prefix else RUN}) "
        "cover four public observations and two sets of energy bins. "
        "Each time is the median in seconds. Each ratio is the median of within-host "
        "ratios with a paired 95% bootstrap interval.\n"
    )
    for k, title in (("wall", "Elapsed time"), ("cpu", "Process CPU time")):
        print(f"## {title}\n")
        print("| Work | Stock | Repeat | Scoped | Stock / scoped | Stock / repeat | Decision |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for row in summary:
            x = row[k]
            times = " | ".join(f"{x['seconds'][r]:.3f}" for r in ARMS)
            print(
                f"| {row['name']} | {times} | {interval(x['speed'])} | "
                f"{interval(x['control'])} | {x['status']} |"
            )
        print()
    print("## Individual elapsed times and peak memory\n")
    print(
        "A denotes stock, B a stock repeat and C the sensitivity scope. Peak RSS in MiB "
        "includes imports, observations and rendering. Warm-up records remain in the files.\n"
    )
    print("| Slot | Order | A | B | C | A / C | Peak MiB A / B / C |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for i, arms in enumerate(records):
        x = summary[0]["wall"]["rows"]
        times = " | ".join(f"{x[k][i]:.3f}" for k in ARMS)
        rss = " / ".join(f"{arms[k]['peak_kib'] / 1024:.1f}" for k in ARMS)
        print(
            f"| [{i}]({prefix}slot{i}.json) | {ORDERS[i]} | {times} | "
            f" {x['stock'][i] / x['current'][i]:.3f}× | {rss} |"
        )
    print(
        "\nThe elapsed total includes scope entry and exit. Both estimates include "
        "fitting and other statistics. Remaining work includes the data products, "
        "joint and stacked fits and plotting. The two timing clocks and overlapping "
        "rows describe a single workflow. See the [method](METHOD.md), "
        "[parity argument](PROOF.md) and [interpretation](README.md)."
    )

    if not prefix:
        print("\n## Public packed prediction measurements\n")
        print(
            "Microseconds per call, taking the median within each host before comparing "
            "six hosts. Each host runs the same vectorized NumPy control twice.\n"
        )
        print("| Bins | NumPy | Repeat | Rust | NumPy / Rust | NumPy / repeat | Decision |")
        print("|---:|---:|---:|---:|---:|---:|---|")
        for x in batches():
            times = " | ".join(f"{x['us'][k]:.2f}" for k in ARMS)
            print(
                f"| {x['bins']:,} | {times} | {interval(x['speed'])} | "
                f"{interval(x['control'])} | {x['status']} |"
            )
        print("\nRecords in order " + ", ".join(f"[{i}](batch{i}.json)" for i in range(6)))
    print("\n## Local packed prediction diagnostic\n")
    print(
        f"[Batch timings]({prefix}scaling.json) use repeated values from four observed spectra. "
        "The baseline is vectorized NumPy. Each value is the median of 12 batch means "
        "in microseconds per call. See the [size protocol](SCALING.md).\n"
    )
    print("| Bins | NumPy | Repeat | Rust | NumPy / Rust | NumPy / repeat | Decision |")
    print("|---:|---:|---:|---:|---:|---:|---|")
    stress = load(HERE / (prefix + "scaling.json"))["tiers"]
    for name in ("medium", "large", "super"):
        batch = stress[name]
        x = paired({k: [r["samples"][k][0] for r in batch["rounds"][1:]] for k in ARMS})
        times = " | ".join(f"{x['seconds'][k] * 1e6 / batch['calls']:.2f}" for k in ARMS)
        print(
            f"| {batch['width'] ** 2:,} | {times} | {interval(x['speed'])} | "
            f"{interval(x['control'])} | {x['status']} |"
        )


if __name__ == "__main__":
    prefix = "first/" if "--first" in sys.argv else ""
    data = read(prefix)
    summary = summarize(data)
    if "--chart" in sys.argv:
        print(json.dumps(summary, separators=(",", ":"), allow_nan=False))
    else:
        report(data, summary, prefix)
