"""Build paired SDSS bootstrap charts and the underlying results table."""

import argparse
import json
import re
from statistics import median

import numpy as np

from docs.benchmarks.development319.run import ARMS, CASES, HERE, SEED, SIZES, expected, orders
from scripts.benchmark_charts import GUIDES, ROOT, chart, summarize

STATS = {"median": "Median", "mean": "Mean", "std": "Standard deviation", "survey": "FITS to ECSV"}


def measurements(tier):
    record = json.loads((HERE / f"{tier}.json").read_bytes())
    rows, groups, _, n = SIZES[tier]
    results = {}
    for case in CASES:
        baseline = record["warmup"]["stock"][case]["output"]
        if record["tier"] != tier:
            raise ValueError("Wrong dataset")
        for arm in ARMS:
            warm = record["warmup"][arm][case]
            if warm["output"] != baseline or warm["calls"] != expected(arm, tier, case):
                raise ValueError("Warm-up outputs or calls")
        clocks = {arm: [] for arm in ARMS}
        for visit, order in zip(record["samples"], orders(ARMS, 3), strict=True):
            if visit["order"] != order:
                raise ValueError("Unbalanced timings")
            for arm in ARMS:
                row = visit["arms"][arm][case]
                if row["output"] != baseline or row["calls"] or row["wall"] <= 0:
                    raise ValueError("Invalid timed sample")
                clocks[arm].append(row["wall"])
        times = {k: np.asarray(v) for k, v in clocks.items()}
        m = summarize(times["stock"], times["current"], times["control"], SEED)
        m["numpy"] = median(times["numpy"]) / 1e6
        m["vector"] = summarize(times["numpy"], times["current"], times["numpy"], SEED)
        m["scope"] = "accelerate_bootstrap"
        m["detail"] = (
            f"{rows:,} spectra · {groups} {'bins' if groups > 1 else 'bin'}"
            if case == "survey"
            else f"{n:,} spectra · 10,000 resamples"
        )
        if not m["stable"]:
            m.update(ratio=None, note="Noisy repeat")
        results[case] = m
    return results


def interval(m):
    if m["ratio"] is None:
        return "—"
    return f"{m['ratio']:.2f}× [{m['low']:.2f}, {m['high']:.2f}]"


def report(data):
    lines = [
        "# Bootstrap estimates from SDSS spectra",
        "",
        "Each time is a median in milliseconds. The speedup columns compare the",
        "named implementation with Rastropy. A value above one favors Rastropy.",
        "Brackets give the 95% interval for the median paired ratio across twelve",
        "rounds. A dash withholds both speedup comparisons when the stock repeat",
        "interval extends outside 0.95–1.05. Its times remain visible.",
        "",
        "[Protocol and cuts](METHOD.md) · [Numerical contract](PROOF.md) · "
        "[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50236589121)",
        "",
        "The [measured revision](https://github.com/BowangLan/rastropy/commit/"
        "70bb8014ebd4212dc112bd63ff172261dd556e8d) used Astropy 7.2.4, NumPy 2.5.5",
        "and a release wheel. Prepared calls use 10,000 resamples. The file job",
        "computes 1,000 median estimates per bin and exports their percentiles.",
        "Each tier used its own runner. Compare implementations within each row.",
    ]
    for tier, metrics in data.items():
        rows, groups, _, n = SIZES[tier]
        doc = json.loads((HERE / f"{tier}.json").read_bytes())
        rss = [
            max(visit["arms"][arm][k]["rss_kib"] for k in CASES for visit in doc["samples"]) / 1024
            for arm in ARMS
        ]
        lines.extend(
            [
                "",
                f"## {tier.title()}",
                "",
                f"The prepared bin has {n:,} spectra. The file job draws {rows * 1000:,}",
                f"indices across {groups} {'bins' if groups != 1 else 'bin'}. "
                f"The CPU was an {doc['host']['model']}.",
                "",
                "| Case | Astropy | Rastropy | NumPy | Astropy / Rastropy | NumPy / Rastropy "
                "| Stock repeat interval |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for case, m in metrics.items():
            left, right = m["repeat_interval"]
            lines.append(
                f"| {STATS[case]} | {m['stock']:,.3f} | {m['scoped']:,.3f} | {m['numpy']:,.3f} | "
                f"{interval(m)} | {interval(m['vector']) if m['stable'] else '—'} | "
                f"[{left:.4f}, {right:.4f}] |"
            )
        lines.extend(
            [
                "",
                f"[Raw rounds]({tier}.json) · Peak RSS in MiB was {rss[0]:.1f} for Astropy,",
                f"{rss[1]:.1f} for the repeat, {rss[2]:.1f} for NumPy and {rss[3]:.1f} for "
                "Rastropy.",
            ]
        )
    return "\n".join(lines) + "\n"


def figures(data):
    for name, title, cases in (
        (
            "bootstrap-small",
            "Bootstrap · 16 spectra",
            [("medium", s) for s in ("std", "mean", "median")],
        ),
        ("bootstrap-files", "SDSS · FITS to ECSV", [(tier, "survey") for tier in SIZES]),
        (
            "bootstrap-bins",
            "Bootstrap · larger bins",
            [(tier, s) for tier in ("large", "super") for s in ("std", "mean", "median")],
        ),
    ):
        rows = []
        for tier, case in cases:
            m = data[tier][case]
            label = "Median by redshift" if case == "survey" else f"bootstrap · np.{case}"
            rows.append((label, m["detail"], m))
        for mobile in (False, True):
            path = ROOT / "assets" / (name + ("-mobile" if mobile else "") + ".svg")
            yield path, chart(title, rows, mobile)


def check_readme(data):
    text = (GUIDES / "catalogs.md").read_text()
    section = text.split("### How fast is bootstrap resampling?", 1)[1].split("\n## ", 1)[0]
    alt = re.search(r'src="\.\./\.\./assets/bootstrap-small\.svg" alt="([^"]+)"', section)[1]
    small = data["medium"]
    expected = [
        f"{small[name]['ratio']:.2f}×"
        for name in ("std", "mean", "median")
        if small[name]["stable"]
    ]
    if re.findall(r"[\d.]+×", alt) != expected or "bootstrap-small-mobile.svg" not in section:
        raise ValueError("Review the catalog guide bootstrap image and description")
    for value in (
        f"{small['std']['stock']:.3f} ms",
        f"{small['std']['scoped']:.3f} ms",
        f"{small['std']['vector']['ratio']:.2f}×",
        f"{data['large']['std']['ratio']:.2f}×",
        f"{data['super']['std']['ratio']:.2f}×",
        f"{data['super']['survey']['stock'] / 1000:.2f} s",
        f"{data['super']['survey']['scoped'] / 1000:.2f} s",
    ):
        if value not in section:
            raise ValueError(f"Missing measured bootstrap result {value}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = {tier: measurements(tier) for tier in SIZES}
    if check:
        check_readme(data)
    for path, body in [(HERE / "REPORT.md", report(data)), *figures(data)]:
        if check:
            if path.read_bytes() != body.encode():
                raise ValueError(f"Regenerate {path}")
        else:
            path.write_bytes(body.encode())


if __name__ == "__main__":
    main()
