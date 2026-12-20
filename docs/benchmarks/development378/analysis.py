"""Compute paired speedups, repeatability and the complete common-call report."""

from collections import Counter
from statistics import median

import numpy as np

from docs.benchmarks.development363.analysis import PROJECT
from docs.benchmarks.development375.analysis import interval, summarize
from docs.benchmarks.development378.selection import signatures
from docs.benchmarks.development378.study import ARMS, MODES, SEED
from docs.benchmarks.development378.tasks import CASES, PRIMARY, TASKS
from docs.benchmarks.development378.verify import JOB, REVISION, RUN, check_samples, read


def analyze(doc):
    check_samples(doc)
    n = len(doc["samples"])
    idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
    raw = {
        k: {a: np.array([s["arms"][a][k] for s in doc["samples"]]) for a in ARMS}
        for k in ("wall", "cpu")
    }
    times = {k: {a: float(median(raw[k][a])) / 1e6 for a in ARMS} for k in raw}
    checks, scores = summarize(raw["wall"], idx, MODES)
    return dict(
        times=times["wall"],
        cpu=times["cpu"],
        checks=checks,
        score=scores["stock-current"],
        rounds=n,
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in ARMS},
    )


def data():
    usage = signatures()
    return {t: dict(**analyze(read(t)), case=CASES[t]._asdict(), usage=usage[t]) for t in TASKS}


def totals(items):
    scores = [items[k]["score"] for k in PRIMARY]
    counts = Counter(s["decision"] if s["stable"] else "Withheld" for s in scores)
    counts["100×"] = sum(s["hundred"] for s in scores)
    return counts


def ratio(q):
    return interval(q["paired"]) if q["stable"] else "Withheld"


def report():
    results = data()
    counts = totals(results)
    host = read("open")["host"]
    print(f"""# Common Astropy calls on the same CPU

[Guide](README.md) · [Protocol](METHOD.md) · [Source]({PROJECT}/tree/{REVISION}) ·
[Hosted job]({PROJECT}/actions/runs/{RUN}/job/{JOB}) · [Manifest](pins.json)

Each time is the median elapsed time in milliseconds for **one batch**
of calls, including the Python loop and scope. Each method has two
independent workers, each with one warm-up and 48 timed visits.
Only the first worker in each pair contributes to the speedup.
Compare paired ratios with both repeat checks. A median of ratios
can differ from a ratio of medians.

* **{counts["Faster"]} faster**, **{counts["Slower"]} slower**,
  {counts["Inconclusive"]} inconclusive and {counts["Withheld"]} withheld on 11 primary examples.
* {counts["100×"]} of 11 cleared 100× at the lower end of the interval.
* The last row uses `Quantity` on a list. It has no additional vote.
  The source survey identifies names and argument forms. It does
  not measure how often the particular data types occur.
* {host["model"]}, one logical CPU, Linux x86-64, CPython {host["python"]},
  Astropy 7.2.4, NumPy 2.5.5, Rastropy 0.13.0 built in release mode.
  Files are warm and local.

| Same call | Batch size | Astropy ms | Rastropy ms | Speedup and 95% interval | Result |
|---|---:|---:|---:|---:|---|""")
    for t, g in results.items():
        c = CASES[t]
        q = g["score"]
        print(
            f"| `{g['usage']['expr']}` | {c.size:,} {c.unit} | {g['times']['stock']:.3f} | "
            f"{g['times']['current']:.3f} | {ratio(q)} | {q['decision']} |"
        )
    print("""
The 95% intervals come from resampling 48 rounds 10,000 times.
Withhold a speedup when either repeat interval extends outside
0.95–1.05. Call a result faster when its median exceeds 1.05
and the lower endpoint exceeds 1. A slowdown requires a median
below 0.95 and an upper endpoint below 1. These intervals do not
include cross-host variation or any multiple-testing adjustment.

## Per-worker timings and repeat checks""")
    for tier, g in results.items():
        c = CASES[tier]
        u = g["usage"]
        desc = "Primary" if tier in PRIMARY else "Additional"
        observed = read(tier)
        print(f"""
### {c.label}

{desc} · [`{u["expr"]}`]({PROJECT}/blob/{REVISION}/examples/common_calls.py#L{u["line"]})
· {c.size:,} {c.unit} · [Raw visits]({tier}.json)

| Method | First ms | Repeat ms | First / repeat and 95% interval |
|---|---:|---:|---:|""")
        for a, label in zip(MODES, ("Astropy", "Rastropy"), strict=True):
            print(
                f"| {label} | {g['times'][a]:.3f} | {g['times'][a + '2']:.3f} | "
                f"{interval(g['checks'][a])} |"
            )
        print("\n| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |")
        print("|---|---:|---:|---:|---:|")
        for a, label in zip(MODES, ("Astropy", "Rastropy"), strict=True):
            cells = " | ".join(f"{g[k][arm]:,.3f}" for k in ("cpu", "rss") for arm in (a, a + "2"))
            print(f"| {label} | {cells} |")
        print("\nDispatch during the Rastropy warm-up\n")
        traces = observed["warmup"]["current"]["calls"]
        for name, n in traces.items():
            print(f"* {n:,} × `{name.replace('|', ' · ')}`")
        if not traces:
            print("* Scalar delegation. Astropy handles every value.")
    print("""
Peak memory includes imports, input preparation and correctness checks.
Dispatch recording was disabled during timing. All samples passed the
[output checks](outcome.py). See the [survey](SOURCES.md) and
[ten project measurements](../../workflow-timings.md) before
extrapolating these examples.""")


if __name__ == "__main__":
    report()
