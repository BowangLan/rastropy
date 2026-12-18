"""Report both campaigns independently using the registered clock and decision rule."""

import json
from statistics import median

import numpy as np
from run import ARMS, HERE, TIERS

CAMPAIGNS = [
    ("Revised build", "", "3292d0146382c15d33c9511812d9dc12f2d182f1", 50218687689),
    ("Initial build", "initial/", "65d3b5228bea7bc44cf870342a30b6dab8baf0e6", 50217834698),
]
WEB = "https://github.com/BowangLan/rastropy"


def read(name):
    return json.loads((HERE / name).read_bytes())


def summarize(doc):
    rows = doc["rounds"][1:]

    if len(rows) != 12 or not doc["complete"]:
        raise ValueError("incomplete timing")

    def clocks(key, arm):
        return np.array([s["samples"][arm][key] for s in rows], dtype=float)

    idx = np.random.default_rng(3152026).integers(12, size=(10000, 12))

    def ratio(a, b):
        r = clocks("wall", a) / clocks("wall", b)
        low, high = np.percentile(np.median(r[idx], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(r), low, high)))

    control = ratio("stock", "control")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def decide(t):
        if not stable:
            return "Unstable control"
        if t[0] > 1.05 and t[1] > 1:
            return "Faster"
        if t[0] < 0.95 and t[2] < 1:
            return "Slower"
        return "Inconclusive"

    stock = ratio("stock", "current")
    other = ratio("numpy", "current")
    return dict(
        seconds={a: float(median(clocks("wall", a))) / 1e9 for a in ARMS},
        cpu={a: float(median(clocks("cpu", a))) / 1e9 for a in ARMS},
        peak={a: max(v["samples"][a]["peak"] for v in doc["rounds"]) / 1024 for a in ARMS},
        control=control,
        stock=stock,
        other=other,
        stable=stable,
        decision=decide(stock),
        against_numpy=decide(other),
        host=doc["host"]["model"],
        planes=doc["reference"]["planes"],
    )


def results(prefix=""):
    return {k: summarize(read(prefix + k + ".json")) for k in TIERS}


def interval(x):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*x)


def report():
    print("""# HI4PI spatial smoothing from FITS to FITS

[Protocol](METHOD.md) · [Second campaign](REPEAT.md) · [Parity limits](PROOF.md)

Each cell gives a median over 12 rounds. Timings include FITS input,
selection, one Gaussian filter per valid spatial plane and a new FITS
output file. The other control uses NumPy to reuse the spectrum and
weights on this particular data layout. Ratios summarize paired visits
with 95% bootstrap intervals. A ratio above one favors Rastropy.
The two builds ran on different hosts. Compare arms within a row.
""")
    for title, prefix, revision, job in CAMPAIGNS:
        print(f"""## {title}

[Source]({WEB}/tree/{revision}) · [Hosted jobs]({WEB}/actions/runs/{job})

### Elapsed milliseconds

| Input | Processed planes | Stock | Repeat | NumPy reuse | Rastropy |
|---|---:|---:|---:|---:|---:|""")
        data = results(prefix)
        for k, v in data.items():
            times = " | ".join(f"{1000 * v['seconds'][a]:,.3f}" for a in ARMS)
            print(f"| [{k}]({prefix}{k}.json) | {v['planes']} / {TIERS[k]} | {times} |")
        print("""
| Input | Stock / Rastropy | NumPy / Rastropy | Stock / repeat | vs stock | vs NumPy |
|---|---|---|---|---|---|""")
        for k, v in data.items():
            ratios = " | ".join(interval(v[a]) for a in ("stock", "other", "control"))
            print(f"| {k} | {ratios} | {v['decision']} | {v['against_numpy']} |")
        print("""
### CPU time and memory

Each pair shows median CPU milliseconds and peak process RSS in MiB.
Peaks include warmup, setup and validation.

| Input | Processor | Stock | Repeat | NumPy reuse | Rastropy |
|---|---|---:|---:|---:|---:|""")
        for k, v in data.items():
            pairs = " | ".join(f"{1000 * v['cpu'][a]:.2f} / {v['peak'][a]:.1f}" for a in ARMS)
            print(f"| {k} | {v['host']} | {pairs} |")
        if not prefix:
            print()


if __name__ == "__main__":
    report()
