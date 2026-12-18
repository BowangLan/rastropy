"""Per-visit averages for the matched, preloaded color calls."""

import json
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development352.analysis import PAIRS, TIERS, decide, record_ratio
from docs.benchmarks.development356.run import ARMS, HERE


def load(tier):
    return json.loads((HERE / f"warm-{tier}.json").read_bytes())


def samples(doc):
    visits = doc["rounds"][1:]
    require(len(visits) == 24, "warm visits")
    return {a: np.array([g["entries"][a]["clocks"] for g in visits]).mean(axis=1) for a in ARMS}


def summarize(doc):
    values = samples(doc)
    draws = np.random.default_rng(3112026).integers(0, 24, size=(10000, 24))
    ratios = []
    for a, b in PAIRS:
        speed = values[a][:, 0] / values[b][:, 0]
        lo, hi = np.percentile(np.median(speed[draws], axis=1), [2.5, 97.5])
        ratios.append([float(median(speed)), float(lo), float(hi)])
    return dict(
        seconds={a: median(v[:, 0].tolist()) / 1e9 for a, v in values.items()},
        cpu={a: median(v[:, 1].tolist()) / 1e9 for a, v in values.items()},
        peak={a: max(g["entries"][a]["rss"] for g in doc["rounds"][1:]) / 1024 for a in ARMS},
        ratios=ratios,
        decisions=[decide(ratios[0], r) for r in ratios[1:]],
    )


def results():
    return {t: summarize(load(t)) for t in TIERS}


def report():
    plan = load("super")["plan"]
    data = results()
    print(f"""
## Preloaded Colorizer calls

[Matched protocol](WARM.md) ·
[Source](https://github.com/BowangLan/rastropy/tree/{plan["host"]["revision"]}) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{plan["run"]})

The separate calls above use unequal import states. In particular the
previous configuration loads the rendering module for the first time.
Use the matched measurements below for the cost of repeated display.
One round contains four calls per arm, with scope setup and exit per
call. Each entry gives median wall and CPU milliseconds per call
over 24 paired rounds and the worker peak in MiB. The peak can include
the parent process memory at launch. It does not isolate allocations
made by the color call.

| Data | CPU | Stock | Repeat | Previous | Current |
|---|---|---|---|---|---|""")
    for t, v in data.items():
        cpu = load(t)["plan"]["host"]["model"]
        cells = " | ".join(
            f"{v['seconds'][a] * 1e3:.3f} / {v['cpu'][a] * 1e3:.3f} / {v['peak'][a]:.1f}"
            for a in ARMS
        )
        print(f"| [{t}](warm-{t}.json) | {cpu} | {cells} |")
    print("""
| Data | Stock / repeat | Stock / current | Previous / current | vs stock | vs previous |
|---|---|---|---|---|---|""")
    for t, v in data.items():
        intervals = " | ".join(map(record_ratio, v["ratios"]))
        print(f"| {t} | {intervals} | {' | '.join(v['decisions'])} |")
