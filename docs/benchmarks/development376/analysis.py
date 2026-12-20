"""Report every registered FITS comparison with both independent repeat checks."""

from itertools import combinations
from statistics import median

import numpy as np

from docs.benchmarks.development363.analysis import PROJECT
from docs.benchmarks.development375.analysis import interval, summarize
from docs.benchmarks.development376.study import ARMS, MODES, SEED
from docs.benchmarks.development376.tasks import BATCH, CALLS, FILES, JOBS, JWST, M13, TASKS
from docs.benchmarks.development376.verify import REVISION, RUNS, check_samples, read

ACTIONS = dict(
    jwst_five="Five planes", stack="Write sum", flags="Count", qc24="Inspect", mean6="Write mean"
)
LABELS = {
    "stock": "Astropy",
    "prior": "Rastropy · general FITS",
    "plain": "Rastropy · getdata default",
    "current": "Rastropy · unsigned",
}
PAIRS = tuple(combinations(MODES, 2))


def pixels(tier):
    files = TASKS[tier].paths
    shape = {JWST: (64, 2048), M13: (1040, 1392)}.get(files, (4128, 2080))
    return shape[0] * shape[1] * CALLS[tier]


def results(doc):
    check_samples(doc)
    tier = doc["tier"]
    n = len(doc["samples"])
    idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
    raw = {
        unit: {
            a: np.array([s["arms"][a][unit] for s in doc["samples"]]) / BATCH[tier] for a in ARMS
        }
        for unit in ("wall", "cpu")
    }
    ms = {u: {a: float(median(v)) / 1e6 for a, v in series.items()} for u, series in raw.items()}
    checks, scores = summarize(raw["wall"], idx, MODES)
    return dict(
        title=TASKS[tier].title,
        calls=CALLS[tier],
        action=ACTIONS.get(tier, "Read"),
        pixels=pixels(tier),
        job=tier in JOBS,
        count=FILES[tier],
        unit="file" if FILES[tier] == 1 else "files",
        rounds=n,
        times=ms["wall"],
        cpu=ms["cpu"],
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in ARMS},
        checks=checks,
        scores=scores,
    )


def data(run="primary"):
    return {t: results(read(t, run)) for t in TASKS}


def report(name="primary"):
    host = read("m13", name)["host"]
    run = {"primary": "Hosted run", "second": "Second machine", "repeat": "Hosted repeat"}[name]
    path = "" if name == "primary" else name + "/"
    run_id, job_id = RUNS[name]
    provenance = (
        "[Hosted comparison](REPORT.md)"
        if not job_id
        else (f"[{run}]({PROJECT}/actions/runs/{run_id}/job/{job_id})")
    )
    context = (
        """
This development machine also ran builds and tests on other logical
CPUs. They can share processor and memory resources with the benchmark.
An interruption during the six-bias export left 12 complete tasks.
We retained them, checked the inputs again and restarted the unfinished
export from warm-up with the same wheel and schedule. We excluded the
15 completed rounds from the interrupted attempt. The last three tasks
ran after the export. Each result below uses one complete 48-round run.
We keep the two machines separate.
"""
        if name == "second"
        else ""
    )
    if name == "repeat":
        context = """
This is the one additional hosted run requested in the [repeat plan](REPLICATION.md).
See the [comparison](CONFIRMATION.md) for the classification on each runner.
"""
    print(f"""# Reading unsigned pixels with fits.getdata · {run}

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source]({PROJECT}/tree/{REVISION}) · {provenance}

Compare **Astropy** to **Rastropy · unsigned** for the effect of
`accelerate_fits_getdata(unsigned=True)`. Two controls show the
general `accelerate_fits()` and the default `accelerate_fits_getdata()`.
The default delegates scaled planes. Every method performs the same
image calls. M13 and bias exports include the file write and close.
The mixed JWST job also returns 60 mapped arrays whose pixel access
can be deferred.

Host · {host["model"]} · one logical CPU · Linux x86-64 · Python
{host["python"]} · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.
{context}
The speedup is the median of 48 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the four approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.
""")
    for tier, g in data(name).items():
        print(
            f"## {g['action']} · {g['title']} · {g['count']:,} {g['unit']} · "
            f"{g['calls']} {'plane' if g['calls'] == 1 else 'planes'}\n"
        )
        unit = "invocation" if BATCH[tier] == 1 else "invocations"
        print(f"[Raw visits]({path}{tier}.json) · {BATCH[tier]} {unit} per visit\n")
        print("| Method | Median ms | Repeat ms | First / repeat |")
        print("|---|---:|---:|---:|")
        for a, name in LABELS.items():
            print(
                f"| {name} | {g['times'][a]:,.3f} | {g['times'][a + '2']:,.3f} | "
                f"{interval(g['checks'][a])} |"
            )
        print("\n| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |")
        print("|---|---|---:|---|---|")
        for a, b in PAIRS:
            pair = g["scores"][a + "-" + b]
            value = interval(pair["paired"]) if pair["stable"] else "Withheld"
            flag = ("Yes" if pair["hundred"] else "No") if pair["stable"] else "—"
            print(f"| {LABELS[a]} | {LABELS[b]} | {value} | {pair['decision']} | {flag} |")
        print("\n| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |")
        print("|---|---:|---:|---:|---:|")
        for a, name in LABELS.items():
            line = " | ".join(f"{g[k][arm]:,.3f}" for k in ("cpu", "rss") for arm in (a, a + "2"))
            print(f"| {name} | {line} |")
        print()
    print(f"""[Binary and record identifiers]({path}pins.json) · [Verification](verify.py)
· [Examples](../../../examples/unsigned_fits.py)

The files are warm and local. All approaches select the same extensions
in the same order. Each exported file or returned collection matches
the pinned [reference](reference.json). These results add no vote
to the [project comparison](../../workflow-timings.md).""")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    jobs = parser.add_mutually_exclusive_group()
    for key in ("second", "repeat"):
        jobs.add_argument("--" + key, action="store_const", const=key, dest="name")
    report(parser.parse_args().name or "primary")
