"""Report all matched Legacy Surveys comparisons and the stock projection experiment."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development362.study import (
    ARMS,
    BLOCKS,
    CLOCKS,
    FIELDS,
    KEEP,
    LAYOUTS,
    PATHS,
    SIZES,
    TASKS,
)
from docs.benchmarks.development362.verify import REVISION, RUN, check_samples, read

PROJECT = "https://github.com/BowangLan/rastropy"
CLOCK_LABEL = dict(stack="hstack", job="FITS job")


def results(doc):
    """All ratios keep each matched visit together, including the two stock layouts."""
    check_samples(doc, BLOCKS[doc["tier"]])
    n = len(doc["samples"])
    indexes = np.random.default_rng(3622026).integers(n, size=(10000, n))
    scores = {}
    jobs = {}
    for layout in LAYOUTS:
        for key in CLOCKS:
            times = {
                arm: np.array([s["arms"][f"{layout}-{arm}"][key]["wall"] for s in doc["samples"]])
                for arm in ARMS
            }
            if key == "job":
                jobs[layout] = times["stock"]
            control = ratios(times["stock"] / times["repeat"], indexes)
            stable = control[1] >= 0.95 and control[2] <= 1.05
            paired = ratios(times["stock"] / times["current"], indexes)
            scores[f"{layout}-{key}"] = dict(
                times={k: float(median(v)) / 1e6 for k, v in times.items()},
                paired=paired,
                control=control,
                stable=stable,
                decision=verdict(paired, stable),
            )
    relative = ratios(jobs["wide"] / jobs["projected"], indexes)
    stable = all(scores[f"{layout}-job"]["stable"] for layout in LAYOUTS)
    projection = dict(paired=relative, stable=stable, decision=verdict(relative, stable))
    return scores, projection


def for_chart(m):
    score, low, high = m["paired"]
    return dict(
        stock=m["times"]["stock"],
        scoped=m["times"]["current"],
        ratio=score if m["stable"] else None,
        low=low,
        high=high,
        stable=m["stable"],
        note={
            "Faster": "",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
        }[m["decision"]],
    )


def comparison(m):
    return interval(m["paired"]) if m["stable"] else "Withheld"


def report():
    print(f"""# Legacy Surveys DR9 · photometry and redshifts

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source]({PROJECT}/tree/{REVISION}) · [Hosted run]({PROJECT}/actions/runs/{RUN})

The same `astropy.table.hstack` call runs in both versions. Rastropy enables
`accelerate_hstack()` for the job. Each job includes one stack. Its time
is already in the FITS job row. The two column choices produce identical
output files for a given size.

Times are wall medians in ms. Ratios are medians of paired wall times
with 95% bootstrap intervals. The repeat column is a second Astropy process.
An unstable stock repeat withholds the speedup. The projection comparison
changes the code in stock Astropy and receives no Rust credit.
""")
    for tier in TASKS:
        doc = read(tier)
        scores, projection = results(doc)
        print(f"## {SIZES[tier]:,} objects → {KEEP[tier]:,} saved to FITS\n")
        print(
            f"[{len(doc['samples'])} rounds]({tier}.json) · {doc['host']['model']} · "
            "one logical CPU\n"
        )
        print("""| Columns | Clock | Astropy | Repeat | Rastropy | Stock/repeat | Speedup | Result |
|---:|---|---:|---:|---:|---|---|---|""")
        for name, m in scores.items():
            layout, key = name.split("-")
            cells = " | ".join(f"{m['times'][arm]:,.3f}" for arm in ARMS)
            print(
                f"| {FIELDS[layout]} | {CLOCK_LABEL[key]} | {cells} | "
                f"{interval(m['control'])} | {comparison(m)} | {m['decision']} |"
            )
        print(
            f"\nStock FITS job with 129 vs. 19 columns, **{comparison(projection)}** "
            f"({projection['decision'].lower()}).\n"
        )
        print("""| Peak process RSS (MiB) | Astropy | Repeat | Rastropy |
|---|---:|---:|---:|""")
        for layout in LAYOUTS:
            last = doc["samples"][-1]["arms"]
            mem = " | ".join(
                f"{last[p]['rss'] / 1024:,.1f}" for p in PATHS if p.startswith(layout + "-")
            )
            print(f"| {FIELDS[layout]} columns | {mem} |")
        print()
    print("""The RSS values include setup, previous visits and validation in each
persistent interpreter. Each size ran on its own worker, with a warm
filesystem. Intervals describe variation within a worker. They do not
estimate variation across computers, sky regions or software versions.""")


if __name__ == "__main__":
    report()
