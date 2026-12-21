"""Retain both field controls and the full calendar grid in an offline comparison."""

import argparse
import json

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.wise_notice import analysis, graphic, review, tables


def range_text(values, decimals=0):
    return " to ".join(f"{x:,.{decimals}f}" for x in values[1:])


def source_table(stats, sample):
    lines = [
        "| Baseline | Reports sent | Total | Sources | Repeats | Near date | Matched sources |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for name, title in tables.NAMES.items():
        for policy in tables.ORDER:
            r = stats[sample][name][policy]
            lines.append(
                f"| {title} | {tables.POLICY[policy]} | {r['reports']:,} | {r['sources']} | "
                f"{r['repeats']} | {r['near']} | {r['matched']} |"
            )
    return lines


def main_pulse(settings):
    (main,) = (r for r in settings if r["days"] == 90 and r["level"] == "flux50")
    lines = [
        "| Baseline | Reports sent | All starts | Enough history | "
        "Loss over all starts, pp [95% interval] |",
        "|---|---|---:|---:|---:|",
    ]
    for name, title in tables.NAMES.items():
        for policy in tables.ORDER:
            r = main[name][policy]
            lines.append(
                f"| {title} | {tables.POLICY[policy]} | {r['all']:.5f}% | "
                f"{r['observed']:.5f}% | {r['loss'][0]:.5f} [{range_text(r['loss'], 5)}] |"
            )
    return lines


def writeup(stats, settings):
    lines = [
        "# What would an observer have seen?",
        "",
        "[Summary](README.md) · [Study plan](METHOD.md) · [Per source](sources.csv) · "
        "[Per visit](visits.csv) · [All review counts and intervals](review.json)",
        "",
        "A report means one opportunity to review a source. Checking a report "
        "can take different amounts of time. The counts below give no estimate of "
        "staff hours. A source matches if at least one report falls within 90 days "
        "of its reference date, inclusive. Multiple reports near the date still "
        "count as one matched source.",
        "",
        "## 582 catalog hosts",
        "",
        *source_table(stats, "host"),
        "",
        "### How many reports and date matches were lost?",
        "",
        "Each row compares with every flag under the **same** baseline. "
        "Intervals use 10,000 paired resamples of 582 source positions.",
        "",
        "| Baseline | Reports sent | Reviews saved [95% interval] | Matches lost [95% interval] |",
        "|---|---|---:|---:|",
    ]
    for name, title in tables.NAMES.items():
        for policy in tables.ORDER[1:]:
            r = stats["host"][name][policy]
            s, m = r["saved"], r["lost"]
            lines.append(
                f"| {title} | {tables.POLICY[policy]} | {s[0]} [{range_text(s)}] | "
                f"{m[0]} [{range_text(m)}] |"
            )
    lines.extend(
        [
            "",
            "## 582 neighboring field sources",
            "",
            *source_table(stats, "field"),
            "",
            "The paired host supplies the reference date. No intrinsic label is known "
            "for the neighboring source. The one observed field flag occurred on "
            "source 114089197.",
            "",
            "## Simulated 90-day increase of 50% in both bands",
            "",
            "We credit only a new flag that also generates a report on the first "
            "affected visit. The conditional denominator includes starts with that "
            "visit and at least two earlier visits. Loss is measured in percentage "
            "points (pp) relative to reporting every flag.",
            "",
            *main_pulse(settings),
            "",
            "## All 49 simulated pulse settings",
            "",
            "Each entry gives the percentage of all starts that trigger a new report "
            "at the first affected visit. The four rightmost columns use Bayesian "
            "Blocks. Reporting rules make no difference to the single-group baseline "
            "here because the unmodified field observations never flagged with it.",
            "",
            "| Days | Increase | One group | Every flag | Start and rise | "
            "Episode start | First per source |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ]
    )
    names = {
        "flux25": "+25%",
        "flux50": "+50%",
        "flux100": "+100%",
        "error4": "4× error",
        "error8": "8× error",
        "W1_only": "W1 only +50%",
        "W2_only": "W2 only +50%",
    }
    for r in settings:
        one = r["plain"]["every"]["all"]
        require(all(v["all"] == one for v in r["plain"].values()), "no earlier field reports")
        cells = " | ".join(f"{r['blocks'][k]['all']:.5f}%" for k in tables.ORDER)
        lines.append(f"| {r['days']} | {names[r['level']]} | {one:.5f}% | {cells} |")
    lines.extend(
        [
            "",
            "The increases use the median flux or median reported error per band. "
            "Each eligible start contributes its exact interval length. "
            "The [injected choices](injected.csv) use zero-based visit indices "
            "and the same source keys and [calendar weights](../wise_history/first_visits.csv) "
            "as the original study. [Totals](settings.csv) use units of 2⁻³⁷ day. "
            "Endpoint conventions do not affect the continuous start distribution.",
            "",
        ]
    )
    return "\n".join(lines).encode()


def explorer(data):
    src = (review.HERE / "explorer.html").read_text()
    require(src.count("__DATA__") == 1, "data slot")
    raw = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    return src.replace("__DATA__", raw).encode()


def artifacts(v, answers):
    args = analysis.evaluate(v, answers)
    files, data = tables.dataset(v, *args)
    return {
        **files,
        "comparison.svg": graphic.chart(args[0]),
        "comparison-mobile.svg": graphic.chart(args[0], mobile=True),
        "compare.html": explorer(data),
        "REPORT.md": writeup(*args[:2]),
    }


def publish(*, check=False, git=False):
    v, answers, _ = review.old.read(git=git)
    for name, raw in artifacts(v, answers).items():
        path = review.HERE / name
        if check:
            require(path.read_bytes() == raw, f"regenerate {name}")
        else:
            path.write_bytes(raw)
        print(name, len(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--git", action="store_true")
    publish(**vars(cli.parse_args()))
