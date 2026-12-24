"""Show gains, losses, eligibility and review workload on the same 64-source panel."""

from docs.benchmarks.bls_objective import analysis as a
from docs.benchmarks.bls_objective import verify
from docs.benchmarks.development275.schedule import require

SCENARIOS = {
    "depth4": "4×",
    "depth2": "2×",
    "depth8": "8×",
    "limit4": "4× with limit",
    "observed": "Unaltered",
    "shuffled": "Shuffled",
}
SETS = dict(all="No screen", screen="Screen", short="Short band", long="Long band")


def pairs(stats):
    records = []
    for case in SCENARIOS:
        for group, result in stats[case].items():
            for metric in ("counts", "supported"):
                change = result[metric].copy()
                low, high = change.pop("interval", (None, None))
                records.append(
                    dict(
                        case=case,
                        group=group,
                        metric=metric,
                        searched=result["considered"],
                        **change,
                        lower_pp=low,
                        upper_pp=high,
                    )
                )
    return a.table(records)


def transitions(stats):
    lines = []
    for group, label in SETS.items():
        for case, name in SCENARIOS.items():
            if group not in stats[case]:
                continue
            r = stats[case][group]
            c = r["counts"]
            interval = "—"
            if "interval" in c and case not in ("observed", "shuffled"):
                lo, hi = c["interval"]
                interval = f"{c['points']:+.2f} [{lo:+.2f}, {hi:+.2f}]"
            lines.append(
                f"| {name} | {label} | {r['considered']} / {c['n']} | "
                f"{c['likelihood']} → {c['snr']} | {c['retained']} | "
                f"{c['gained']} | {c['lost']} | {c['missed']} | {interval} |"
            )
    return lines


def diagnostic(stats):
    lines = []
    for case, name in SCENARIOS.items():
        r = stats[case]["all"]
        for key, score in zip(a.SCORES, a.LABELS, strict=True):
            d = r["diagnostics"][key]
            direct = (
                "—"
                if case in ("observed", "shuffled")
                else f"{d['direct']} / {d['tied']} / {d['half']} / {d['double']}"
            )
            lines.append(
                f"| {name} | {score} | {direct} | {d['long']} | {d['veto']} | "
                f"{d['sparse']} | {d['post']} | {r['counts'][key]} | "
                f"{d['attainable']} | {r['supported'][key]} |"
            )
    return lines


def clocks(costs):
    lines = []
    for case, name in {**SCENARIOS, "combined": "**All cases**"}.items():
        stock, rust = (costs[case][arm] for arm in ("stock", "rust"))
        require(
            all(stock[key] == rust[key] for key in ("eligible", "visits")),
            "same measured sample",
        )
        lines.append(
            f"| {name} | {stock['eligible']} | {stock['cpu'] / 60:,.2f} | "
            f"{rust['cpu'] / 60:,.2f} | {stock['wall'] / 60:,.2f} | "
            f"{rust['wall'] / 60:,.2f} | {stock['mib']:,.1f} | {rust['mib']:,.1f} |"
        )
    return lines


def report(rows, stats, costs, counts):
    c = stats["depth4"]["all"]["counts"]
    require(len(rows) == counts["cases"] == 384 and c["n"] == 64, "full survey")
    require(
        sum(r["periods"] for r in rows) == counts["periods"]
        and sum(r["no_fit"] for r in rows) == counts["no_fit"]
        and sum(r["delegated"] for r in rows) == counts["delegated"],
        "undefined positions and routes",
    )
    require(costs["combined"]["stock"]["eligible"] == counts["eligible"] == 383, "eligible")
    lines = [
        "# Comparing two eclipse scores on 64 Gaia positions",
        "",
        "[Study plan](METHOD.md) · [Charts](README.md) · "
        "[Paired changes](field-pairs.csv) · [Fits and later tests](field-outcomes.csv) · "
        "[All process costs](field-visits.csv) · [Job records](gaia-digests.json)",
        "",
        "The two scores rank exactly the same trial boxes with equal weights. "
        "The injected depths use each source’s median magnitude error. We use "
        "the first maximum and require every post-search cut. A match is within "
        "one grid step in frequency at the winning band’s spacing. On unaltered "
        "and shuffled photometry we count every surviving candidate for review.",
        "",
        "<picture>",
        '  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">',
        f'  <img src="recovery.svg" alt="At four times the reference depth scale, likelihood '
        f'recovered {c["likelihood"]} and SNR recovered {c["snr"]} of 64 injected eclipses.">',
        "</picture>",
        "",
        "[Download the offline chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/"
        "docs/benchmarks/bls_objective/survey.html) and open it locally. Select any source to "
        "follow it from the original photometry through all four injections and the shuffle. "
        "Switch the screen on or off. The time panel keeps every eligible search.",
        "",
        "## Recovery and review",
        "",
        "The arrow goes from likelihood to depth signal-to-noise (SNR). "
        "SNR only is a gain and likelihood only is a loss. **4× without a screen** "
        "is the primary comparison. The rows by assigned injection band use 32 "
        "positions each. All other rows keep 64, including every source excluded "
        "by a screen or detection limit.",
        "",
        "| Data | Selection | Searched | Counts | Both | SNR only | Likelihood only | "
        "Neither | Change in percentage points [95% interval] |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        *transitions(stats),
        "",
        "The intervals use the same 10,000 paired resamples of the 64 positions. "
        "They describe variation in this set with these assigned signals. The same "
        "positions and observations recur across rows. One within-filter shuffle "
        "per source cannot measure a population false-alarm rate.",
        "",
        "## What happened to the first peak?",
        "",
        "This table uses every eligible light curve. The four numbers in the third "
        "column count direct first matches, direct matches found only among other "
        "equal maxima, half-period matches and double-period matches, before cuts. "
        "Only the first kind can earn recovery credit. Too wide means more than "
        "half an orbit, veto means near 0.02 or 0.1 days and sparse means fewer "
        "than five observations in the box. A peak may fail several cuts.",
        "",
        "| Data | Score | Direct / tie only / half / double | Too wide | Veto | "
        "Sparse | Pass cuts | Counted | Test possible | Later support |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *diagnostic(stats),
        "",
        "The last three columns start with recovered injections or control leads. "
        "The fixed-phase test on 54,190 later measurements requires a one-sided "
        "tail at most 1/1,280. Some observing dates make this impossible even if "
        "the box separates all in-eclipse and out-of-eclipse measurements. See "
        "[the test](../phase_coverage.py) and [the inputs](../eclipse_selection/METHOD.md). "
        "These later observations have also been used in earlier comparisons.",
        "",
        "## Astropy and Rastropy on depth SNR",
        "",
        "All times below are **minutes**. Each side gets one fresh process per "
        "position and scenario, with the same objective and inputs. Times include "
        "period grids and both searches, including fallback. Reading the data and "
        "verification are outside the clock. Memory is the largest process RSS in "
        "MiB including verification. Elapsed totals sum individual intervals on "
        "several hosts. Single visits provide no estimate of repeatability.",
        "",
        "| Data | Eligible | Astropy CPU | Rastropy CPU | Astropy elapsed | "
        "Rastropy elapsed | Astropy MiB | Rastropy MiB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *clocks(costs),
        "",
        f"The [22 jobs](https://github.com/BowangLan/rastropy/actions/runs/{verify.RUNS['gaia']}) "
        f"at [`{verify.REVISION[:7]}`]"
        f"(https://github.com/BowangLan/rastropy/tree/{verify.REVISION}) "
        f"recorded {counts['visits']} visits and {counts['periods']:,} periods per implementation. "
        f"{counts['native']} bands took the Rust path. {counts['delegated']} went back to Astropy "
        f"for {counts['no_fit']:,} undefined trial fits. The original fast routine leaves six "
        "companion fields undefined at these positions. We require the same positions, periods "
        "and negative-infinite powers there and compare all eight arrays elsewhere. "
        f"The independent check includes {counts['maxima']:,} equal band maxima, "
        "every no-fit period and all winning masks. This is empirical agreement on the "
        "recorded inputs. [Numerical scope](../snr_screen/PROOF.md)",
        "",
        "Rebuild the period axes, refit recorded peaks and undefined trials with "
        "Astropy and regenerate every report in memory. Run from a full checkout.",
        "",
        "```sh",
        "uv run --locked python -m docs.benchmarks.bls_objective.fields "
        "--git --grids --refit --check",
        "```",
        "",
    ]
    return "\n".join(lines)
