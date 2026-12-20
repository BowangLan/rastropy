"""Side-by-side launch-through-exit timings, including the stock control."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMIT = "3101479c3d841a9a0bc617160906099b3e6989fa"
RUN = "https://github.com/BowangLan/rastropy/actions/runs/50564664164"
CASES = {
    "maps": ("20 sky maps", "431,105 spectra binned"),
    "medium": ("Jackknife · 1 bin", "7,441 spectra"),
    "large": ("Jackknife · 8 bins", "55,027 spectra"),
    "super": ("Jackknife · 199 bins", "283,225 spectra"),
}


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def rows():
    for tier, (name, detail) in CASES.items():
        doc = read(tier)
        summary = doc["summary"]
        clocks = summary["median_ns"]
        ctl = summary["stock_over_repeat"]
        mid, lo, hi = summary["stock_over_rastropy"]
        stable = ctl[1] >= 0.95 and ctl[2] <= 1.05 and summary["rust_calls"] > 0
        note = ""
        if not stable:
            note = "Noisy repeat"
        elif mid < 1 / 1.05 and hi < 1:
            note = "Slower"
        elif mid <= 1.05 or lo <= 1:
            note = "Below 5% gain" if 1 < mid <= 1.05 and lo > 1 else "No clear gain"
        yield (
            name,
            detail,
            dict(
                tier=tier,
                stock=clocks["stock"] / 1e6,
                scoped=clocks["rastropy"] / 1e6,
                repeat=clocks["repeat"] / 1e6,
                control=ctl,
                stable=stable,
                ratio=mid if stable else None,
                low=lo,
                high=hi,
                note=note,
                scopes=doc["measurements"]["scopes"],
                calls=summary["rust_calls"],
            ),
        )


def interval(values):
    mid, lo, hi = values
    return f"{mid:.3f}× [{lo:.3f}, {hi:.3f}]"


def report():
    print(f"""# SDSS scripts from Python launch to exit

[Design](METHOD.md) · [Source revision](https://github.com/BowangLan/rastropy/commit/{COMMIT}) ·
[Hosted runs]({RUN}) · [Interactive chart](compare.html)

Each row starts three new Python processes per round, all pinned to one
logical CPU. Astropy and the control run the original file directly.
Rastropy runs that file through the scope launcher. The clock includes
startup, imports, file I/O, analysis, output and interpreter shutdown.
The filesystem cache is warm. Each row has its own host and baseline.

## Median wall times in seconds

| Script | Selection | Astropy | Rastropy | Repeat | Astropy / Rastropy, 95% interval | Verdict |
|---|---|---:|---:|---:|---:|---|""")
    for label, detail, m in rows():
        summary = read(m["tier"])["summary"]
        gain = interval(summary["stock_over_rastropy"]) if m["stable"] else "Withheld"
        print(
            f"| [{label}]({m['tier']}.json) | {detail} | {m['stock'] / 1000:.5f} | "
            f"{m['scoped'] / 1000:.5f} | {m['repeat'] / 1000:.5f} | {gain} | {summary['verdict']} |"
        )
    print("""
## Controls and output checks

| Script | CPU | Astropy / repeat, 95% interval | Files | Output bytes | Rust calls in warmup |
|---|---|---:|---:|---:|---:|""")
    for name, _, info in rows():
        details = read(info["tier"])["measurements"]
        obs = details["observed"]
        print(
            f"| {name} | {details['system']['model']} | {interval(info['control'])} | "
            f"{obs['files']} | {obs['bytes']:,} | {info['calls']} |"
        )
    print("""
The first three processes warm up each case. All 24 scored rounds are
retained. The table reports the median ratio within paired rounds, which
may differ slightly from the ratio of column medians. Intervals use
10,000 whole-round bootstrap samples. The full stock repeat interval must
fit within 0.95 to 1.05. A gain requires a median above 1.05 and a lower
endpoint above one. The map estimate has an interval above one but falls
below the practical threshold.

All 300 launches matched the corresponding stock output fingerprint.
The runner checks file names, file bytes and both output streams. The
accelerated warmup recorded 20 copies and 20 strips for the maps. Each
jackknife bin recorded a mean, median and standard deviation. There was
no tracing during the scored rounds. The public records contain digests,
not the files themselves. [Replay the stock scripts](check_outputs.py)
to compare them with both the earlier independent output records and
the hosted directory fingerprints.

These timings describe the programs and machines listed here. They
cannot determine how much of the time came from startup alone. Earlier
in-process measurements have different machines and timing boundaries.
The data provide no new votes in the ten-project workflow comparison.""")


if __name__ == "__main__":
    report()
