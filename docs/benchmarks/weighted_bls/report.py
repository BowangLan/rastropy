"""Report the fixed-goal and per-band diagnostics before interpreting the timings."""

from docs.benchmarks.bls_objective import known_report as previous
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.weighted_bls import analysis as a
from docs.benchmarks.weighted_bls import study, verify


def diagnostics(windows, score):
    entries = [r for r in windows if r["objective"] == score]
    require(len(entries) == 132, "both bands, both weights")
    lines = [
        "## Which measurements contributed to the score?",
        "",
        "An independent scalar reconstruction checked the winning period, score, depth,",
        "duration and center for every band before recording the fitted weights.",
        "The phase bins used in scoring can select different observations from",
        "the geometric eclipse mask. We compare **identities** even when the",
        "counts agree. A small residual means the total weight outside the",
        "winning bins is less than half the smallest single-epoch weight.",
        "See [the binning diagnostic](BOXES.md) and [all individual boxes](boxes.csv).",
        "",
        "| Weights | Winners | N | Bins differ from mask "
        "| More in bins | More in mask | Small residual |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for weighted, choice in enumerate(a.NAMES):
        for global_only in (False, True):
            rows = [
                r
                for r in entries
                if r["weighted"] == bool(weighted) and (not global_only or r["global_peak"])
            ]
            require(len(rows) == (33 if global_only else 66), "winners")
            different = sum(r["bin_digest"] != r["mask"] for r in rows)
            require(
                different == sum(bool(r["mask_only"] + r["bins_only"]) for r in rows), "identities"
            )
            label = "Overall" if global_only else "Both bands"
            lines.append(
                f"| {choice} | {label} | {len(rows)} | {different} | "
                f"{sum(r['binned'] > r['in_transit'] for r in rows)} | "
                f"{sum(r['binned'] < r['in_transit'] for r in rows)} | "
                f"{sum(r['residual'] for r in rows)} |"
            )
    flagged = [r for r in entries if r["residual"]]
    if flagged:
        lines.extend(
            [
                "",
                "### Windows with very little weight outside",
                "",
                "The following fits deserve scrutiny. Retain the original decisions.",
                "",
                "| Target | Weights | Band | Global winner | Remaining weight / minimum |",
                "|---|---|---|---|---:|",
            ]
        )
        for row in flagged:
            lines.append(
                f"| {row['name']} | {a.NAMES[int(row['weighted'])]} | {row['band']} | "
                f"{'Yes' if row['global_peak'] else 'No'} | "
                f"{row['outside_weight'] / row['minimum_weight']:.5g} |"
            )
    return lines


def changes(stars, score, stats):
    keys = a.pair(score)
    count = stats["change"]
    lines = [
        f"Equal weights matched **{count['0']} of 15** periods. Accounting for",
        f"the reported errors matched **{count['1']} of 15**.",
        "",
        *previous.summary(count, stats["changes"]),
        "",
        "The first choice assigns equal weights. The second uses inverse variances.",
        "Each fit uses both bands and every original trial frequency.",
        "",
    ]
    for label, left, right in (("Gained", False, True), ("Lost", True, False)):
        names = [
            r["name"]
            for r in stars
            if r["primary"] and r[keys[0]]["direct"] == left and r[keys[1]]["direct"] == right
        ]
        require(len(names) == count[label.lower()], "paired labels")
        lines.append(f"- {label} {', '.join(names) if names else 'none'}")
    return lines


def report(stars, stats, meta, windows, score):
    key = a.LABELS[score]
    keys = a.pair(score)
    labels = dict(zip(a.NAMES, keys, strict=True))
    batches = [r["measurement"][score] for r in stars]
    stats = stats[score]
    check = meta["weighted"][score]
    lines = [
        f"# {key} with and without reported errors",
        "",
        "[Both objectives](README.md) · [Plan](METHOD.md) · [Every solution](periods.csv) · "
        "[All process visits](visits.csv) · [Recorded fingerprints](journals.json)",
        "",
        "## First-peak matches in the 15 in-range systems",
        "",
        *changes(stars, score, stats),
        "",
        *previous.compare(labels, stats["labels"]),
        "",
        "## Every binary",
        "",
        *previous.targets(stars, keys, a.NAMES, stats["changes"]),
        "",
        *diagnostics(windows, score),
        "",
        "## Timings with the reported errors",
        "",
        f'The same `objective="{score}"` and per-observation `dy` were used in every',
        "timed call. Each method searched 428,950,215 periods. The unweighted",
        "fits come from separate studies and enter only the scientific comparison.",
        "",
        "Sum the clock for CSV input, preparation, both grids, the two public power",
        "calls, the selected masks and candidates. Scope entry and exit count.",
        "Exclude interpreter startup, imports, hashing, additional tied solutions",
        "and matching against known periods. Resample whole systems within each",
        "of the five hosts, with 10,000 matched draws and seed 3832026.",
        "",
        *previous.totals(stats["timing"]),
        "",
        "## Equality with Astropy",
        "",
        f"All {check['visits']} workers finished. Each accelerated pass included",
        f"{check['native']} native calls and {check['delegated']} delegations. Of the",
        f"{check['trials']:,} trials, {check['missing']:,} had no valid fit.",
        "On those trials negative infinite power must match and the other",
        "six output slots are unspecified. The full call must delegate.",
        "Every defined output, array layout, mask, and candidate was compared",
        "in the original run. The checks include bindings, warnings, input",
        "state and native library identity.",
        "",
        "The [verifier](verify.py) also reconstructs the original period axes and refits",
        f"the {check['maxima']:,} tied and unique band maxima, plus each no-fit point.",
        "The [proof](PROOF.md) covers the numerical bound for discarding",
        "windows. Measured equality applies to the tested inputs and builds.",
        "Errors can depend on magnitude. Reweighting these observations can",
        "change which periods rank highest. It does not establish a better",
        "noise model or a detection rate for new systems.",
        "",
        "Linux x86-64, CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5.",
        "",
        f"[Earlier Rust]({previous.GIT}/tree/{study.OLD}) · "
        f"[Measured Rust]({previous.GIT}/tree/{verify.REVISION}) · "
        "[Source and data credits](../keller_sample/README.md)",
        "",
        *previous.batches(batches, score, verify.RUN, verify.JOBS[score]),
        "",
    ]
    return "\n".join(lines)
