"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from docs.benchmarks.development341.analysis import compare, interval
from docs.benchmarks.development351.run import matched
from docs.benchmarks.development351.verify import JOB, MINUIT, REVISION, SCAN_JOB, SIZES, read


def visits():
    for i in range(8):
        records = read(f"slot{i}.json")["results"]
        yield {row["role"]: row for row in records if row["phase"] == "timed"}


def tutorial(clock=0):
    groups = list(visits())

    def elapsed(row, part):
        if part == "Minuit fits":
            return sum(t[1 + clock] for t in row["optimizations"])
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
        for part in ("Full tutorial", "Both estimators", "Minuit fits", "Energy slices")
    }


def scales(clock=0):
    for n in SIZES:
        groups = read(f"scale-{n}.json")["rounds"][1:]
        values = {arm: [] for arm in matched.ARMS}
        for group in groups:
            for row in group:
                values[matched.ROLES[row["arm"]]].append(row["ns"][clock])
        yield n, compare(values, "control", "current")


def table(title, rows):
    print(f"""### {title} seconds

|Task|Stock|Repeat|Prior|Batch|Stock / Batch|Prior / Batch|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|""")
    for task, row in rows:
        times = " | ".join(f"{v:.4f}" for v in row["times"])
        ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
        print(f"| {task} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")


def report():
    print(f"""# Minuit normalization fits in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Three sizes](https://github.com/BowangLan/rastropy/actions/runs/{SCAN_JOB}) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Times are medians of eight hosts for the tutorial and eight rounds on
one host per size for standalone fits. Ratios use the matched visits with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices and the 132 Minuit fits. All are part of the full
tutorial. The fit clock omits the outer method guard in the tutorial.
Standalone clocks include it and both scopes. Raw ratios remain in
the table for unstable rows.
""")
    for clock, kind in enumerate(("Elapsed", "Process CPU")):
        print(f"## {kind}\n")
        print(
            "Prior includes scans and copies. Batch combines spectra at one Minuit trial value.\n"
        )
        table("Tutorial", tutorial(clock).items())
        print("\nPrior enables WStat and shared covariance. Batch adds minuit_batch=True.\n")
        table("Standalone", [(f"{n:,} spectra", row) for n, row in scales(clock)])
        print()
    print("## Timed visits by host\n")
    print("Peak resident memory includes tutorial checks and excludes the standalone loop.\n")
    print("|Slot|Host CPU|Objective calls|Batched|Stock MiB|Repeat MiB|Prior MiB|Batch MiB|")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for i, group in enumerate(visits()):
        model = read(f"slot{i}.json")["info"]["cpu"]
        calls = group["current"]["calls"]
        sizes = " | ".join(f"{group[k]['peak_kib'] / 1024:.1f}" for k in matched.ARMS)
        total = sum(row[3] for row in group["current"]["optimizations"])
        print(f"| {i} | {model} | {total} | {calls[MINUIT]} | {sizes} |")
    print("\n## Standalone optimization runs\n")
    print("Peak memory covers all visits, preparation and checks in each process.\n")
    print("|Spectra|Host CPU|Evaluations per fit|Batched|Peak MiB|")
    print("|---:|---|---:|---:|---:|")
    for n in SIZES:
        doc = read(f"scale-{n}.json")
        info = doc["info"]
        row = next(r for r in doc["rounds"][1] if r["arm"] == "D")
        print(
            f"| {n} | {info['cpu']} | {row['observed']['nfev']} | "
            f"{row['calls'][MINUIT]} | {info['peak_kib'] / 1024:.1f} |"
        )


if __name__ == "__main__":
    report()
