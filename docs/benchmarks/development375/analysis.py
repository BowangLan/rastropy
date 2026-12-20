"""Compute every prespecified ZScale comparison and both worker checks."""

from itertools import combinations
from math import prod
from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import ratios, verdict
from docs.benchmarks.development363.analysis import PROJECT
from docs.benchmarks.development375.study import SEED, arms, modes, truth
from docs.benchmarks.development375.tasks import BATCH, SHEETS, TASKS
from docs.benchmarks.development375.verify import REVISION, RUN, check_samples, read

TITLES = {
    "horse": "Horsehead Nebula",
    "vv124": "VV124 science exposure",
    "flat3": "Three g-band flats",
    "dark3": "Three darks",
    "bias6": "Six biases · shared range",
    "each6": "Six biases · separate ranges",
    "all24": "Mixed set · shared range (stress test)",
    "each24": "Mixed set · separate ranges",
    "hst": "Hubble ACS",
    "hst_masked": "Hubble ACS · quality mask",
    "tess": "TESS · single exposure",
    "tess_cube": "TESS · ten exposures",
}
LABELS = {
    "stock": "Astropy",
    "manual": "Astropy + NumPy slice",
    "current": "Rastropy · ZScale",
    "prior": "Rastropy · FITS",
    "combo": "Rastropy · FITS + ZScale",
}


def consistent(interval):
    return interval[1] >= 0.95 and interval[2] <= 1.05


def summarize(series, idx, methods):
    checks = {a: ratios(series[a] / series[a + "2"], idx) for a in methods}
    scores = {}
    for a, b in combinations(methods, 2):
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
    spec = TASKS[tier]
    n = len(doc["samples"])
    idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
    raw = {
        u: {
            a: np.array([s["arms"][a][u] for s in doc["samples"]]) / BATCH[tier] for a in arms(tier)
        }
        for u in ("wall", "cpu")
    }
    ms = {u: {a: float(median(v)) / 1e6 for a, v in series.items()} for u, series in raw.items()}
    checks, scores = summarize(raw["wall"], idx, modes(tier))
    ref = truth(tier)["pixels"]
    image = ref["data"]
    return dict(
        title=TITLES[SHEETS.get(tier, tier)],
        sheet=tier in SHEETS,
        count=len(spec.paths),
        calls=spec.fits,
        dtype=image["dtype"],
        shape=image["shape"],
        pixels=prod(image["shape"]),
        valid=sum(p["valid"] for p in ref["ranks"]),
        contrast=spec.contrast,
        png=doc["answer"].get("png", {}).get("size"),
        rounds=n,
        times=ms["wall"],
        cpu=ms["cpu"],
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in arms(tier)},
        checks=checks,
        scores=scores,
    )


def data():
    return {tier: results(read(tier)) for tier in TASKS}


def interval(triple):
    mid, lo, hi = triple
    return f"{mid:.3f}× [{lo:.6f}, {hi:.6f}]"


def report():
    host = read("horse")["host"]
    print(f"""# Timing ZScale and FITS previews

[Protocol](METHOD.md) · [Measured source]({PROJECT}/tree/{REVISION}) ·
[Hosted run]({PROJECT}/actions/runs/{RUN}) · [Verification](verify.py)

Host · {host["model"]} · one logical CPU · Linux x86-64 · CPython
{host["python"]} · Astropy 7.2.4 · NumPy 2.5.5 · Pillow 13.0.0 · Rust release.

Compare the same calls in one round. Ratios above one favor the second
method. Numbers in brackets are 95% bootstrap intervals. A ratio is withheld
when either repeat interval leaves 0.95–1.05. A gain needs a median above
1.05 and a lower bound above one. For a slowdown the median must fall below
0.95 and the upper bound below one. Count 100× only if the lower bound
reaches 100. Peak RSS includes setup, validation and imports.

The NumPy slice is a separate algorithm control. FITS alone changes reads
with ordinary ZScale. ZScale alone changes sample selection with ordinary
FITS reads. The combination uses both scopes. All scopes enter and exit
inside the timer. The mixed set has a deliberately extreme shared range.
""")
    for tier, g in data().items():
        methods = modes(tier)
        label = "FITS to PNG" if g["sheet"] else "In memory"
        print(f"## {label} · {g['title']}\n")
        print(
            f"[Raw visits]({tier}.json) · {g['rounds']} rounds · "
            f"Calls per visit {BATCH[tier]} · Ranges per call {g['calls']} · "
            f"{g['valid']:,} valid of {g['pixels']:,} pixels · "
            f"contrast {g['contrast']}" + (f" · {g['png']:,} PNG bytes" if g["sheet"] else "")
        )
        print("\n| Method | Median ms | Repeat ms | First / repeat |")
        print("|---|---:|---:|---:|")
        for a in methods:
            print(
                f"| {LABELS[a]} | {g['times'][a]:,.3f} | {g['times'][a + '2']:,.3f} | "
                f"{interval(g['checks'][a])} |"
            )
        print("\n| Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |")
        print("|---|---|---:|---|---|")
        for a, b in combinations(methods, 2):
            score = g["scores"][a + "-" + b]
            value = interval(score["paired"]) if score["stable"] else "Withheld"
            flag = ("Yes" if score["hundred"] else "No") if score["stable"] else "—"
            print(f"| {LABELS[a]} | {LABELS[b]} | {value} | {score['decision']} | {flag} |")
        print("\n| Method | CPU ms | Repeat CPU ms | Peak MiB | Repeat peak MiB |")
        print("|---|---:|---:|---:|---:|")
        for a in methods:
            line = " | ".join(f"{g[k][arm]:,.3f}" for k in ("cpu", "rss") for arm in (a, a + "2"))
            print(f"| {LABELS[a]} | {line} |")
        print()
    print("""[Record identities](pins.json) · [Pixel evidence](reference.json) ·
[Assumptions and parity gaps](PROOF.md) · [Preview script](../../../examples/zscale_sheet.py)

These warm, single-host results describe the listed images. They do not
estimate the fraction of astronomers' work that would benefit.""")


if __name__ == "__main__":
    report()
