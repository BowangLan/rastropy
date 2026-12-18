"""Derive paired wall time, memory and control tables from the four hosted jobs."""

from statistics import median

import grid
import numpy as np
from overlay import HERE, read

LABELS = {
    "tutorial": "H I tutorial",
    "hhli": "Herschel · initial",
    "explicit": "Herschel · revised",
}
GRIDS = ("Marker pairs", "Frame boundaries", "Medium field", "Large field", "Entire image")


def comparison(visits, field, other):
    times = {
        k: np.array([field(g["samples"][k]) for g in visits])
        for k in ("stock", "control", other, "current")
    }
    n = len(visits)
    draws = np.random.default_rng(3182026).integers(n, size=(10000, n))

    def ratio(num, den):
        values = times[num] / times[den]
        interval = np.percentile(np.median(values[draws], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(values), *interval)))

    control = ratio("stock", "control")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def decide(pair):
        r, lo, hi = pair
        if not stable:
            return "Unstable control"
        if r > 1.05 and lo > 1:
            return "Faster"
        if r < 1 / 1.05 and hi < 1:
            return "Slower"
        return "Inconclusive"

    speed = ratio("stock", "current")
    extra = ratio(other, "current")
    return dict(
        seconds={k: median(v) / 1e9 for k, v in times.items()},
        speed=speed,
        extra=extra,
        control=control,
        stable=stable,
        decision=decide(speed),
        incremental=decide(extra),
        peak={k: max(g["samples"][k]["peak"] for g in visits) / 1024 for k in times},
    )


def guides(part="total"):
    return {
        name: comparison(
            read(HERE / f"{name}.json")["rounds"][1:], lambda v: v["ns"][part], "previous"
        )
        for name in LABELS
    }


def grids(part="wall"):
    raw = read(HERE / "grid.json")["rounds"]
    return {size: comparison(raw[size][1:], lambda v: v[part], "bulk") for size in grid.SHAPES}


def interval(value):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*value)


def table(data, guide=True):
    extra = "Prior" if guide else "Bulk"
    print(
        f"| Workload | Stock | Repeat | {extra} | Rastropy "
        f"| Stock / Rastropy | {extra} / Rastropy | Stock / repeat | vs stock | vs {extra} |"
    )
    print("|---|---:|---:|---:|---:|---|---|---|---|---|")
    for name, m in data.items():
        label = LABELS[name] if guide else f"{grid.SHAPES[name][0]:,} positions"
        times = " | ".join(f"{v * 1000:,.3f}" for v in m["seconds"].values())
        ratios = " | ".join(interval(m[k]) for k in ("speed", "extra", "control"))
        print(f"| {label} | {times} | {ratios} | {m['decision']} | {m['incremental']} |")


def main():
    print("""# Timing WCSAxes overlays

[First jobs](https://github.com/BowangLan/rastropy/actions/runs/50233337318) ·
[Explicit epochs and image grid](https://github.com/BowangLan/rastropy/actions/runs/50234013655) ·
[Protocol](METHOD.md) · [Grid construction](GRID.md) · [Parity](PROOF.md)

Times are medians in milliseconds. Ratios are medians of paired
within-round ratios with 95% bootstrap intervals. A noisy stock repeat
disqualifies that row. All ratios above one favor the denominator.

## Analysis including all figures

Stock and repeat use the original packages. Prior enables six existing
scopes. Rastropy adds the WCSAxes scope. The two Herschel jobs ran
independently. Compare only within a row.
""")
    table(guides())
    for part, title in (
        ("hi", "H I analysis before final rendering"),
        ("render_exit", "Final drawing and scope exit"),
    ):
        print(f"\n## {title}\n")
        table(guides(part))
    print("""
## FK5 to Galactic positions

Stock, repeat and Rastropy process the same batches and concatenate
the transformed pairs. Bulk uses a single stock call with all positions.
The scoped time includes its initial stock call and validation.

### Elapsed milliseconds
""")
    table(grids(), False)
    print("\n### Process CPU milliseconds\n")
    table(grids("cpu"), False)
    print("""
## Peak memory and raw records

Maximum process high-water RSS in MiB across timed visits. The grid
workers stay alive across sizes, so their peaks include earlier sizes.

| Records | CPU | Stock | Repeat | Prior or bulk | Rastropy |
|---|---|---:|---:|---:|---:|""")
    for name, m in {**guides(), **grids()}.items():
        src = name if name in LABELS else "grid"
        title = LABELS[name] if name in LABELS else f"{grid.SHAPES[name][0]:,} positions"
        cpu = read(HERE / f"{src}.json")["host"]["model"]
        rss = " | ".join(f"{v:.1f}" for v in m["peak"].values())
        print(f"| [{title}]({src}.json) | {cpu} | {rss} |")
    print("\n## Traced overlay calls\n")
    print("| Workload | Initial checks | Other Astropy calls | Rust |")
    print("|---|---:|---:|---:|")
    for key, title in LABELS.items():
        trace = read(HERE / f"{key}.json")["rounds"][0]["samples"]["current"]["dispatch"]
        calls = {reason: n for op, _, reason, n in trace if op.startswith("wcsaxes.")}
        print(f"| {title} | {calls['first']} | {calls.get('reference', 0)} | {calls['rotation']} |")


if __name__ == "__main__":
    main()
