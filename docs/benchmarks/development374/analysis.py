"""Report every registered FITS comparison with both independent repeat checks."""

from itertools import combinations
from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import ratios, verdict
from docs.benchmarks.development363.analysis import PROJECT
from docs.benchmarks.development374.study import ARMS, BATCH, MODES, SEED, TASKS
from docs.benchmarks.development374.tasks import CALLS, FILES
from docs.benchmarks.development374.tasks import TASKS as DETAILS
from docs.benchmarks.development374.verify import REVISION, RUN, check_samples, read

TITLES = {t: DETAILS[t].title for t in TASKS}
ACTIONS = {t: "Map" for t in TASKS}
ACTIONS.update(
    tess_copy="Copy",
    jwst_five="Map and convert",
    flags="Count",
    crop="Cut out",
    m13="Convert",
    stack="Add",
)
LABELS = {
    "stock": "Astropy · open",
    "prior": "Rastropy · open with general FITS",
    "current": "Rastropy · open",
    "single": "Astropy · getdata",
    "direct": "Rastropy · getdata",
}
PAIRS = tuple(combinations(MODES, 2))


def consistent(interval):
    return interval[1] >= 0.95 and interval[2] <= 1.05


def summarize(series, idx):
    checks = {a: ratios(series[a] / series[a + "2"], idx) for a in MODES}
    scores = {}
    for a, b in PAIRS:
        paired = ratios(series[a] / series[b], idx)
        stable = consistent(checks[a]) and consistent(checks[b])
        scores[a + "-" + b] = dict(
            paired=paired,
            decision=verdict(paired, stable),
            stable=stable,
            hundred=bool(stable and paired[1] >= 100),
        )
    return checks, scores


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
    checks, scores = summarize(raw["wall"], idx)
    return dict(
        title=TITLES[tier],
        calls=CALLS[tier],
        action=ACTIONS[tier],
        indices=DETAILS[tier].indices,
        count=FILES[tier],
        unit="file" if FILES[tier] == 1 else "files",
        rounds=n,
        times=ms["wall"],
        cpu=ms["cpu"],
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in ARMS},
        checks=checks,
        scores=scores,
    )


def data():
    return {t: results(read(t)) for t in TASKS}


def interval(triple):
    mid, lo, hi = triple
    return f"{mid:.3f}× [{lo:.6f}, {hi:.6f}]"


def report():
    host = read("horse")["host"]
    print(f"""# Opening once and reading images separately

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Measured source]({PROJECT}/tree/{REVISION}) · [Hosted run]({PROJECT}/actions/runs/{RUN})

Each row times one complete task with the stated number of files.
**Open** uses one `fits.open` per file. **Getdata** uses one
`fits.getdata` per requested plane. Compare the first and third methods
for the `accelerate_fits_open()` speedup and the fourth and fifth for
`accelerate_fits_getdata()`. The second uses `accelerate_fits()` with
`fits.open`. Other comparisons may change the access pattern.

Mapped reads may defer pixel access. The JWST five-plane task includes
converting the quality data, and the TESS copy reads all science pixels.
Both specialized scopes delegate the M13 conversions. The cutout and sum
include writing and closing the output FITS file.

Host · {host["model"]} · one logical CPU · Linux x86-64 · Python
{host["python"]} · Astropy 7.2.4 · NumPy 2.5.5 · Rust release build.

The speedup is the median of 50 within-round ratios, with a paired
95% bootstrap interval. Elapsed and CPU medians in milliseconds refer
to one whole invocation. Each of the five approaches has an independent
repeat. Withhold a comparison if either repeat interval leaves 0.95–1.05.
A gain needs a median above 1.05 and a lower endpoint above 1.
A slowdown needs a median below 0.95 and an upper endpoint below 1.
A 100× result requires a lower endpoint of at least 100. Peak memory
in MiB includes imports, preparation and checks in each worker.
""")
    for tier, g in data().items():
        print(
            f"## {g['action']} · {g['title']} · {g['count']:,} {g['unit']} · "
            f"{g['calls']} {'plane' if g['calls'] == 1 else 'planes'}\n"
        )
        unit = "invocation" if BATCH[tier] == 1 else "invocations"
        print(f"[Raw visits]({tier}.json) · {BATCH[tier]} {unit} per visit\n")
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
    print("""[Binary and record identifiers](pins.json) · [Verification](verify.py)
· [Example](../../../examples/fits_open_images.py)

The files are warm and local. All approaches select the same extensions
in the same order. Opening once and reading separately can have different
mapping lifetimes. Each is checked against its own reference.
These results add no vote to the
[project comparison](../../workflow-timings.md).""")


if __name__ == "__main__":
    report()
