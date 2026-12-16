"""Rebuild comparisons from validated measurements. No network or timing."""

import json
import re
import sys
from statistics import median

import numpy as np
import slots
from measure import HERE, SIZES, previous, require, validate

ARMS = previous.ARMS
PAIRS = (("stock", "current"), ("stock", "previous"), ("previous", "current"), ("stock", "control"))
RESAMPLES = np.random.default_rng(2822026).integers(0, 8, (10_000, 8))


def compare(a, b):
    ratios = np.asarray(a) / np.asarray(b)
    require(ratios.shape == (8,), "round count")
    ratio = float(np.median(ratios))
    lo, hi = np.percentile(np.median(ratios[RESAMPLES], axis=1), [2.5, 97.5]).tolist()
    if lo >= 100:
        decision = "At least 100×"
    elif ratio > 1.05 and lo > 1:
        decision = "Gain"
    elif ratio < 1 / 1.05 and hi < 1:
        decision = "Regression"
    else:
        decision = "Inconclusive"
    return dict(ratio=ratio, low=lo, high=hi, decision=decision)


def results(name, data):
    if name == "adapted":
        slots.validate(data)
        title = "Astroplan · corrected tutorial"
    else:
        require(data["case"] == name and name in SIZES, "catalog name")
        validate(data)
        title = f"Kepler · {SIZES[name][1]:,} windows"
    rows = data["records"]
    timed = rows[4:]
    clocks = {arm: [r["elapsed_ns"] for r in timed if r["arm"] == arm] for arm in ARMS}
    pairs = [compare(clocks[a], clocks[b]) for a, b in PAIRS]
    control = pairs[-1]
    stable = control["low"] >= 0.95 and control["high"] <= 1.05
    control["decision"] = "Stable" if stable else "Unstable"
    if not stable:
        for p in pairs[:-1]:
            p["decision"] = "Inconclusive"
    return dict(
        name=name,
        title=title,
        stable=stable,
        pairs=pairs,
        model=rows[0]["host"]["model"],
        seconds={arm: median(clocks[arm]) / 1e9 for arm in ARMS},
        rss={arm: max(r["peak_kib"] for r in rows if r["arm"] == arm) / 1024 for arm in ARMS},
        cpu={arm: median(r["cpu_ns"] for r in timed if r["arm"] == arm) / 1e9 for arm in ARMS}
        if name in SIZES
        else {},
        error_ps=max(rows[0]["validation_s"]) * 1e12 if name in SIZES else None,
    )


def records():
    return [results(name, previous.read(HERE / f"{name}.json")) for name in (*SIZES, "adapted")]


def chart(file):
    return re.sub(
        r'(<script id="records" type="application/json">).*?(</script>)',
        lambda m: (
            m[1]
            + json.dumps(records(), sort_keys=True, separators=(",", ":"), allow_nan=False)
            + m[2]
        ),
        file,
        flags=re.S,
    )


def report(rows):
    print("""# Time arithmetic measurements

The [protocol](METHOD.md) defines the eight balanced rounds, independent
stock control, single CPU, warmup and inclusion rules. These are ratios
of paired wall times. Values in brackets are 95% bootstrap intervals.
The two accelerated configurations use identical scopes per task.
The [corrected tutorial](SCHEDULE.md) uses a separate stock check.
The original tutorial and the rejected stock comparison have no speed
estimate. Read the [interpretation and limitations](README.md).

| Task | Astropy / current | Astropy / previous | Previous / current | Astropy / control |
|---|---:|---:|---:|---:|""")
    for r in rows:
        parts = [
            f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}] {p['decision']}"
            for p in r["pairs"]
        ]
        print("| " + r["title"] + " | " + " | ".join(parts) + " |")
    for key, title, precision in (
        ("seconds", "Median wall time in seconds", 6),
        ("cpu", "Median process CPU time in seconds", 6),
        ("rss", "Largest process high-water mark in MiB", 1),
    ):
        print(f"\n## {title}\n")
        print("| Task | Astropy | Control | Previous | Current |")
        print("|---|---:|---:|---:|---:|")
        for r in rows:
            if r[key]:
                print(
                    "| "
                    + r["title"]
                    + " | "
                    + " | ".join(f"{r[key][arm]:.{precision}f}" for arm in ARMS)
                    + " |"
                )
    print("""
Wall and CPU summaries use the median per worker. Median ratios can
differ from ratios of these medians. CPU times were recorded for
Kepler only. Process memory includes setup and may include checks
from previous iterations. The three Kepler prefixes overlap. The
largest discrepancy against the centered extended precision check
is reported in picoseconds. Both date words match Astropy byte for byte.

| Task | CPU | Largest difference in ps | Archive |
|---|---|---:|---|""")
    for r in rows:
        name = r["name"]
        diff = "—" if r["error_ps"] is None else f"{r['error_ps']:.4f}"
        print(f"| {r['title']} | {r['model']} | {diff} | [{name}]({name}.json) |")


if __name__ == "__main__":
    if sys.argv[1:] == ["--chart"]:
        file = HERE / "results.html"
        file.write_text(chart(file.read_text()))
    else:
        report(records())
