"""Compare complete survey searches, keeping the baseline repeat separate."""

import json
from pathlib import Path
from statistics import median

from docs.benchmarks.development353.analysis import ARMS, compare

HERE = Path(__file__).resolve().parent
SEED = 3552026
COUNTS = {"ztf": (1, 8, 32), "holdout": (4, 16, 64)}
SIZES = ("medium", "large", "super")
TITLES = {"ztf": "ZTF field 558", "holdout": "White dwarf candidates"}
SOURCE = "320c5524ba0fabd2a30ab2dbd762138c3b817eef"


def load(name, folder=HERE):
    return json.loads((folder / f"{name}.json").read_bytes())[name]


def verdict(control, result):
    if control[1] < 0.95 or control[2] > 1.05:
        return "Unstable"
    return "Faster" if result[1] > 1.05 else "Inconclusive"


def summarize(rows):
    groups = {arm: [r for r in rows if r["arm"] == arm and r["index"]] for arm in ARMS}
    if any([r["index"] for r in group] != list(range(1, 9)) for group in groups.values()):
        raise ValueError("Need all eight paired rounds")
    series = {arm: [r["elapsed_ns"] for r in group] for arm, group in groups.items()}
    result = compare(series, SEED)
    result.update(
        decision=verdict(result["control"], result["stock"]),
        incremental=verdict(result["control"], result["extra"]),
        cpu={arm: median(r["cpu_ns"] for r in group) / 1e9 for arm, group in groups.items()},
        rss={arm: max(r["rss_kib"] for r in group) / 1024 for arm, group in groups.items()},
    )
    return result


def samples(task, record=None):
    if record is None:
        record = load(task)
    for tier, size in zip(SIZES, COUNTS[task], strict=True):
        if task == "ztf":
            visits = sum(n for _, n in record["plan"]["stars"][:size])
            label = f"{size} star" + ("s" if size > 1 else "")
            periods = 2048
        else:
            visits = record["counts"][tier]["observations"]
            label = f"{size} candidates"
            periods = 512
        yield dict(
            name=label,
            detail=f"{visits:,} visits · {size * periods:,} trials",
            **summarize(record["series"][tier]),
        )


def interval(triple):
    mid, lo, hi = triple
    return f"{mid:.3f}× [{lo:.3f}, {hi:.3f}]"


def report():
    print("# Box least squares on ZTF DR24\n")
    print(
        "[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) · "
        f"[Source](https://github.com/BowangLan/rastropy/tree/{SOURCE})\n"
    )
    print("""Eight paired rounds on one CPU per survey after warmup. Wall and CPU times
are medians in seconds. Peak RSS is the maximum process high-water mark
in MiB. Stock and Repeat use Astropy. Prior and Current enable the same
Rastropy scope with different Rust implementations. Each job begins with
selected measurements in memory and ends with periods, masks and models.
The two largest jobs are the primary comparisons.\n""")
    for task, title in TITLES.items():
        record = load(task)
        print(f"## {title}\n")
        print(
            f"[Measurements]({task}.json) · [Public run]"
            f"(https://github.com/BowangLan/rastropy/actions/runs/{record['job']}) · "
            f"{record['host']['model']}\n"
        )
        data = list(samples(task, record))
        print("|Sample|Work|Stock|Repeat|Prior|Current|\n|---|---|---:|---:|---:|---:|")
        for row in data:
            times = "|".join(f"{t:.6f}" for t in row["times"].values())
            print(f"|{row['name']}|{row['detail']}|{times}|")
        print(
            "\nPaired median ratios with 95% bootstrap intervals. An unstable repeat "
            "withholds both speed claims for that row.\n"
        )
        print("|Sample|Stock / current|Decision|Prior / current|Decision|Stock / repeat|")
        print("|---|---|---|---|---|---|")
        for row in data:
            print(
                f"|{row['name']}|{interval(row['stock'])}|{row['decision']}|"
                f"{interval(row['extra'])}|{row['incremental']}|{interval(row['control'])}|"
            )
        print("\n|Sample|Metric|Stock|Repeat|Prior|Current|\n|---|---|---:|---:|---:|---:|")
        for row in data:
            for key, label, digits in [("cpu", "CPU seconds", 6), ("rss", "RSS MiB", 2)]:
                values = "|".join(f"{v:.{digits}f}" for v in row[key].values())
                print(f"|{row['name']}|{label}|{values}|")
        if task != "holdout":
            print()


if __name__ == "__main__":
    report()
