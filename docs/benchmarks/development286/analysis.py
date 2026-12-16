"""Read the archived jobs and summarize complete paired rounds."""

import json
from statistics import median

from run import ARMS, HERE, m

from docs.benchmarks.development285.analysis import estimates, interval

TIERS = ("medium", "large", "super")
TITLES = {
    "mosaic": "Mosaic workflow",
    "changing": "Changing detectors",
    "cold": "First mapping",
    "pair": "Both mapping calls",
    "hot": "Repeat mapping",
}


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())[tier]


def duration(record, mode):
    if mode == "mosaic":
        return record["mosaic"]["wall"]
    if mode == "changing":
        return sum(c["wall"] for c in record["changing"]["calls"])
    if mode == "pair":
        return sum(record["mapping"][c]["wall"] for c in ("cold", "hot"))
    return record["mapping"][mode]["wall"]


def analyze(doc, mode):
    tier = doc["tier"]
    n = m.TIERS[tier]
    values = {a: [duration(row["arms"][a], mode) for row in doc["samples"]] for a in ARMS}
    pairs = estimates(values)
    label = "Full guide" if tier == "super" and mode == "mosaic" else f"{n} tiles"
    return dict(
        mode=mode,
        tier=tier,
        title=f"{label} · {TITLES[mode].lower()}",
        pairs=pairs,
        seconds={a: median(seq) / 1e9 for a, seq in values.items()},
        stable=pairs[-1]["decision"] == "Stable",
    )


def series():
    return [analyze(read(t), mode) for mode in TITLES for t in TIERS]


def report():
    print("""# First-pass grid measurements

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are median elapsed seconds over eight balanced rounds on a single
logical CPU. Ratios are paired medians and 95% percentile bootstrap
intervals. The two stock arms run Astropy without importing Rastropy.
Previous uses the original reuse scope and current uses the new
projection scope. Changing detectors disables the cache in both builds.
Only the complete eight-tile mosaic counts as a project.
""")
    records = series()
    for mode, title in TITLES.items():
        print(f"## {title}\n")
        print(
            "| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current "
            "| Stock/control | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---|---|---|---|---|")
        for row in (r for r in records if r["mode"] == mode):
            t = row["tier"]
            times = " | ".join(f"{row['seconds'][a]:.5f}" for a in ARMS)
            ratios = " | ".join(map(interval, row["pairs"]))
            status = " | ".join(
                p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
            )
            print(f"| [{t}]({t}.json) | {times} | {ratios} | {status} |")
        print()
    print("""## Memory and machine

Maximum RSS in MiB across all visits, including warmup. The two records
per worker are cumulative high-water marks from startup through the
mosaic observer and through the final detector. An earlier allocation
can set both peaks. Cache payload is separate from RSS.

| Cut | Through | Stock | Control | Previous | Current | CPU |
|---|---|---:|---:|---:|---:|---|""")
    for t in TIERS:
        d = read(t)
        visits = [d["warmup"], *(row["arms"] for row in d["samples"])]
        for phase in ("mosaic", "changing"):
            peak = [max(v[a][phase]["rss_kib"] for v in visits) / 1024 for a in ARMS]
            line = " | ".join(f"{x:.1f}" for x in peak)
            print(f"| {t} | {phase} | {line} | {d['host']['model']} |")


if __name__ == "__main__":
    report()
