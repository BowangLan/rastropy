"""Summarize matched fresh interpreters. Each plot uses the same source as the tables."""

import json
from statistics import median

import numpy as np

from docs.benchmarks.development353.driver import HERE
from docs.benchmarks.development353.sky.collect import SEED, SIZES

NOTEBOOK = {
    "full": ("Full notebook", "17 cells · 9 plots"),
    "scatter": ("Five scatter cells", "Masking, folding and plots"),
    "masked": ("Masked transits", "Cell 25 · two scatter layers"),
    "search": ("Transit searches", "Cells 15 and 32 with plots"),
}
MAP = {
    "job": ("Sky map to PNG", "Table, SkyCoord and WCSAxes"),
    "legend": ("Legend placement", "Legend.get_window_extent"),
    "count": ("Ten point counts", "Bbox.count_contains"),
}
SCATTER = (19, 25, 29, 36, 39)
ARMS = ("stock", "control", "previous", "current")


def read(p):
    return json.loads((HERE / p).read_bytes())


def decide(repeat, result):
    if repeat[1] < 0.95 or repeat[2] > 1.05:
        return "Unstable"
    mid, low, high = result
    if mid > 1.05 and low > 1:
        return "Faster"
    if mid < 0.95 and high < 1:
        return "Slower"
    return "Inconclusive"


def compare(values, seed):
    n = len(values["stock"])
    draws = np.random.default_rng(seed).integers(0, n, size=(10000, n))

    def compare_pair(top, bottom):
        paired = np.asarray(values[top]) / np.asarray(values[bottom])
        lo, hi = np.percentile(np.median(paired[draws], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(paired), lo, hi)))

    repeat = compare_pair("stock", "control")
    ratio = compare_pair("stock", "current")
    result = dict(
        times={arm: median(x) / 1e9 for arm, x in values.items()},
        control=repeat,
        stock=ratio,
        decision=decide(repeat, ratio),
    )
    if "previous" in values:
        extra = compare_pair("previous", "current")
        result.update(extra=extra, incremental=decide(repeat, extra))
    return result


def notebook(record):
    def value(row, clock):
        if clock == "full":
            return row["elapsed_ns"]
        if clock == "search":
            return row["search_cell_ns"]
        cells = SCATTER if clock == "scatter" else (25,)
        return sum(row["cell_wall_ns"][f"cell-{c}"] for c in cells)

    return {
        clock: compare(
            {arm: [value(g["samples"][arm], clock) for g in record["rounds"][1:]] for arm in ARMS},
            2782026,
        )
        for clock in NOTEBOOK
    }


def sky(record):
    visits = record["rounds"][1:]
    result = {}
    for task in MAP:
        cpu, rss, wall = {}, {}, {}
        for arm in ("stock", "control", "current"):
            rows = [g["samples"][arm] for g in visits]
            times = [r["clocks"][task] for r in rows]
            cpu[arm] = median(v["cpu"] / v.get("batch", 1) for v in times) / 1e9
            rss[arm] = max(r["rss_kib"] for r in rows) / 1024
            wall[arm] = [v["wall"] / v.get("batch", 1) for v in times]
        result[task] = dict(compare(wall, SEED), cpu=cpu, rss=rss)
    return result


def results():
    return notebook(read("kepler.json")), {t: sky(read("sky/" + t + ".json")) for t in SIZES}


def fmt(v):
    return f"{v[0]:.3f}× [{v[1]:.3f}, {v[2]:.3f}]"


def report():
    book, maps = results()
    ids = read("pins.json")
    print("""# Kepler light curves and ZTF sky maps

[Kepler protocol](METHOD.md) · [Sky map protocol](sky/METHOD.md) ·
[Evidence and assumptions](PROOF.md) · [Charts](README.md)

Stock and repeat run the original astronomy packages in separate
processes. Each host uses one logical CPU. Times are medians. Speedups
are medians of ratios within matched rounds with 95% bootstrap intervals.
An unstable repeat withholds the speed claim. Raw ratios remain visible.
""")
    for key in ("kepler", "sky"):
        item = ids[key]
        print(
            f"[{key.capitalize()} source]"
            f"(https://github.com/BowangLan/rastropy/tree/{item['revision']}) · "
            f"[Hosted run](https://github.com/BowangLan/rastropy/actions/runs/{item['job']})\n"
        )
    print("""## Kepler-69

Eight rounds following warmup. Only the full process clock counts
towards the ten-project comparison. The scatter group includes cell 25.
Both groups are already in the full time. Prior enables transit search,
clipping, binning, unit parsing and FITS acceleration. Current adds
`accelerate_plot_legends()`. Both use the same release wheel.

|Seconds|Stock|Repeat|Prior|Current|Stock / current|Prior / current|
|---|---:|---:|---:|---:|---|---|""")
    for key, row in book.items():
        times = "|".join(f"{v:.4f}" for v in row["times"].values())
        print(f"|{NOTEBOOK[key][0]}|{times}|{fmt(row['stock'])}|{fmt(row['extra'])}|")
    print("\n|Task|Stock / repeat|vs stock|vs prior|\n|---|---|---|---|")
    for key, row in book.items():
        print(f"|{NOTEBOOK[key][0]}|{fmt(row['control'])}|{row['decision']}|{row['incremental']}|")
    print(f"\n[Notebook records](kepler.json) · {read('kepler.json')['host']['model']}")
    print("""
## ZTF DR24

Twelve rounds after warmup at each size. The two smaller views sample
the same field at regular row intervals. Each worker times three tasks
separately. Every full job reads the three catalog columns, builds
the sky coordinates and projection, draws the plot and encodes the PNG.
The other two timings repeat the legend layout and test ten prepared
rectangles respectively. Current enables only the plotting scope.
CPU time and elapsed time are milliseconds. Peak process RSS includes
all operations and checks in the worker.
""")
    for task, (name, _) in MAP.items():
        print(f"""### {name}

|Positions|Stock|Repeat|Current|Stock / current|Stock / repeat|Decision|
|---:|---:|---:|---:|---|---|---|""")
        for t, n in SIZES.items():
            row = maps[t][task]
            times = "|".join(f"{v * 1000:.4f}" for v in row["times"].values())
            print(f"|{n:,}|{times}|{fmt(row['stock'])}|{fmt(row['control'])}|{row['decision']}|")
        print("\n|Positions|Stock CPU|Repeat CPU|Current CPU|\n|---:|---:|---:|---:|")
        for t, n in SIZES.items():
            times = "|".join(f"{v * 1000:.4f}" for v in maps[t][task]["cpu"].values())
            print(f"|{n:,}|{times}|")
        print()
    print(
        "### Peak memory in MiB\n\n|Positions|Host|Stock|Repeat|Current|\n|---:|---|---:|---:|---:|"
    )
    for t, n in SIZES.items():
        mem = "|".join(f"{v:.1f}" for v in maps[t]["job"]["rss"].values())
        model = read("sky/" + t + ".json")["plan"]["host"]["model"]
        print(f"|[{n:,}](sky/{t}.json)|{model}|{mem}|")


if __name__ == "__main__":
    report()
