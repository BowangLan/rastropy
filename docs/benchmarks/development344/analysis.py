"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from docs.benchmarks.development341.analysis import compare, interval
from docs.benchmarks.development344.run import matched
from docs.benchmarks.development344.verify import JOB, MAP, REVISION, SIZES, WCS, read


def visits():
    for i in range(8):
        records = read(f"slot{i}.json")["results"]
        yield {row["role"]: row for row in records if row["phase"] == "timed"}


def tutorial(clock=0):
    groups = list(visits())

    def elapsed(row, part):
        if part == "Energy slices":
            return sum(t[clock] for t in row["slices"])
        slots = {"Both estimators": (72, 105)}
        intervals = [row["times"][i] for i in slots[part]] if part in slots else row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Both estimators", "Energy slices")
    }


def scales(clock=0):
    groups = list(visits())
    for n in SIZES:
        values = {
            arm: [g[arm]["copies"][str(n)]["times"][clock] for g in groups] for arm in matched.ARMS
        }
        yield n, compare(values, "control", "current")


def table(title, rows):
    print(f"""### {title} seconds

|Task|Stock|Repeat|Prior|Maps|Stock / Maps|Prior / Maps|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|""")
    for task, row in rows:
        times = " | ".join(f"{v:.4f}" for v in row["times"])
        ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
        print(f"| {task} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")


def report():
    print(f"""# Map copies in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Each time is a median across hosts. Speedups use within-host pairs with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices. Both are part of the full tutorial.
""")
    for clock, kind in enumerate(("Elapsed", "Process CPU")):
        print(f"## {kind}\n")
        print(
            "Prior includes region and WCS copies. Maps adds geometry copies for spectrum maps.\n"
        )
        table("Tutorial", tutorial(clock).items())
        print("\nPrior uses region and WCS copies. Maps enables maps=True in the region scope.\n")
        table("Standalone", [(f"{n:,} copies", row) for n, row in scales(clock)])
        print()
    print("## Timed visits by host\n")
    print("Peak resident memory includes tutorial checks and excludes the standalone loop.\n")
    print("|Slot|Host CPU|WCS component copies|Map copies|Stock MiB|Repeat MiB|Prior MiB|Maps MiB|")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for i, group in enumerate(visits()):
        model = read(f"slot{i}.json")["info"]["cpu"]
        calls = group["current"]["calls"]
        sizes = " | ".join(f"{group[k]['peak_kib'] / 1024:.1f}" for k in matched.ARMS)
        print(f"| {i} | {model} | {calls[WCS]} | {calls[MAP]} | {sizes} |")


if __name__ == "__main__":
    report()
