"""All binary labels and implementation costs, retaining later ties and failed cuts."""

from docs.benchmarks.bls_objective import analysis as a
from docs.benchmarks.bls_objective import binaries, study, verify
from docs.benchmarks.bls_screen import report as timing
from docs.benchmarks.development275.schedule import require

GIT = "https://github.com/BowangLan/rastropy"
GROUPS = {
    "bounded": "Table 1, in range",
    "1_keller": "Table 1, all",
    "A3_keller": "A3, Keller",
    "A3_burdge": "A3, Burdge",
    "A4_keller": "A4, Keller",
    "A4_burdge": "A4, Burdge",
    "all": "All, preferred",
    "all_keller": "All, Keller",
    "all_burdge": "All with Burdge",
}


def compare(labels, subjects):
    lines = [
        "A direct match uses the first global maximum within one frequency",
        "step, before any cuts. Other ties count additional systems with a",
        "different equal maximum in range. Half and quarter refer to the",
        "published period and can overlap the other-tie count.",
        "",
        "| Label sample | Fit | Stars | Direct | Other tie | Half | Quarter | Miss |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group, name in GROUPS.items():
        for label, k in labels.items():
            r = subjects[k][group]
            require(r["n"] == r["direct"] + r["twice"] + r["four"] + r["missed"], "classification")
            lines.append(
                f"| {name} | {label} | {r['n']} | {r['direct']} | {r['other_tied']} | "
                f"{r['twice']} | {r['four']} | {r['missed']} |"
            )
    lines.extend(
        [
            "",
            "Subgroups overlap. Miss excludes recognized half and quarter periods.",
            "Preferred labels use Keller on Table 1 and A3, Burdge orbital periods on",
            "A4. Alternative labels never change a fit or the primary denominator.",
            "",
            "### What if we applied the search cuts?",
            "",
            "The first two counts describe stars passing each cut independently.",
            "The final columns count direct matches surviving the indicated cuts.",
            "The fit ran on every system.",
            "",
            "| Label sample | Fit | Initial screen | Post-search "
            "cuts | Direct and post | Direct and both |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for group in ("bounded", "all"):
        for label, k in labels.items():
            r = subjects[k][group]
            lines.append(
                f"| {GROUPS[group]} | {label} | {r['pre']} | "
                f"{r['post']} | {r['relaxed']} | {r['kept']} |"
            )
    return lines


def outcome(r):
    if r["direct"]:
        return "Match"
    if r["closest_steps"] <= 1:
        return "Other tie"
    harmonic = r["labels"][r["ref"]]["harmonic"]
    return {2: "Half", 4: "Quarter", None: "Miss"}[harmonic]


def targets(stars, keys, labels, changes):
    left, right = labels
    lines = [
        "Days are rounded for display. The calculations use unrounded frequencies.",
        "A changed mask means a different set of observations in the winning",
        "`transit_mask`, even if the total count looks the same. A minus sign",
        "on a Table 1 row marks a period outside the nominal search range.",
        "",
        f"| System | Table | Reference | {left} | Outcome | {right} | Outcome | Mask changed |",
        "|---|---|---:|---:|---|---:|---|---|",
    ]
    for star, change in zip(stars, changes, strict=True):
        lfit, rfit = (star[k] for k in keys)
        mask = "Yes" if change["mask"] else "No"
        tag = star["table"] + (" −" if star["table"] == "1" and not star["primary"] else "")
        lines.append(
            f"| {star['name']} | {tag} | {star['period']:.9f} | "
            f"{lfit['days']:.9f} | {outcome(lfit)} | "
            f"{rfit['days']:.9f} | {outcome(rfit)} | {mask} |"
        )
    return lines


def totals(stats):
    lines = timing.results({"costs": stats})
    return [
        line.replace(
            "(METHOD.md#timing-rule-and-fixed-budgets)",
            "(../bls_screen/METHOD.md#timing-rule-and-fixed-budgets)",
        )
        for line in lines
    ]


def batches(stars, group, run, jobs):
    lines = [
        "| Journal | Runner | Entries |",
        "|---|---|---:|",
    ]
    for i, job in enumerate(jobs):
        k = f"{group}{i:02d}.jsonl"
        matches = [r for r in stars if r["job"] == job]
        processors = {s["model"] for s in matches}
        require(len(processors) == 1 and matches, "host")
        lines.append(
            f"| [{k}]({k}) | [{matches[0]['model']}]({GIT}/actions/runs/{run}/job/{job}) | "
            f"{len(matches)} |"
        )
    return lines


def summary(c, changes):
    total = len(changes)
    counts = {k: sum(r[k] for r in changes) for k in changes[0]}
    return [
        f"Of the {c['n']} in-range Table 1 systems, **{c['retained']} matched with both**,",
        f"{c['lost']} with the first choice alone, {c['gained']} with the second alone and",
        f"{c['missed']} with neither. Across all {total} "
        f"binaries, {counts['period']} first-peak periods",
        f"changed, {counts['band']} switched bands, {counts['mask']} masks changed and",
        f"{counts['cuts']} post-search decisions changed.",
    ]


def render(stars, stats, counts):
    c, changes = binaries.transitions(stars, a.SCORES)
    check = counts["known"]
    labels = dict(zip(a.LABELS, a.SCORES, strict=True))
    require((c["0"], c["1"]) == tuple(stats["labels"][k] for k in a.SCORES), "direct matches")
    lines = [
        "# How does depth signal-to-noise perform on 33 ZTF binaries?",
        "",
        "[Study plan](METHOD.md) · [Every published period](periods.csv) · "
        "[198 timings](known-visits.csv) · [Fingerprints](known-digests.json)",
        "",
        f"The default likelihood score recovered **{c['0']} of 15** periods.",
        f"Depth signal-to-noise (SNR) recovered **{c['1']} of 15** on the same",
        "grids. Both implementations agreed for each objective. These labels",
        "were known before the experiment. This is a comparison on a selected",
        "sample and cannot estimate the yield of a blind search.",
        "",
        "## What changed with the score?",
        "",
        *summary(c, changes),
        "",
        *compare(labels, stats["known"]),
        "",
        "## Every binary",
        "",
        *targets(stars, a.SCORES, a.LABELS, changes),
        "",
        "## What did we time?",
        "",
        "**Depth SNR only**, with unit weights in all three implementations.",
        "The likelihood outcomes are from the [earlier search](../keller_sample/README.md).",
        "We require the same ordered photometry, input state, trial arrays,",
        "duration grid and no-fit positions. The objectives can maximize",
        "different scores at different phases. Neither is a speed optimization",
        "of the other. We refitted the full grid with SNR.",
        "",
        "The clock runs during input, preparation, grid construction, both public",
        "calls, first peak selection and post-search cuts. It includes scope entry",
        "and exit. It excludes import, startup, evaluation of published labels,",
        "hashing, extra tied peaks and downloads. We resample whole targets",
        "within each of the five hosts 10,000 times with seed 3832026. The",
        "intervals describe changes of target mix within these hosts.",
        "",
        *totals(stats["timing"]),
        "",
        "## What matched Astropy?",
        "",
        f"We checked **{check['periods']:,} trial periods** per pass over 20,879",
        f"observations. The Rust code handled {check['native']} band calls and delegated",
        f"{check['delegated']}. There were {check['no_fit']:,} no-fit periods. We require the same",
        "negative infinite power there and exclude the six unspecified fields",
        "only in those positions. Every recorded comparison checked the eight",
        "defined arrays by byte digest, layouts, warnings, input snapshots,",
        "method restoration, winner order, masks and cuts.",
        "",
        f"Reconstructing all trial axes and refitting all {check['maxima']} band maxima",
        "with Astropy is a second check. It tests individual solutions. The",
        "archived periodogram digests alone cannot prove that a different",
        "input or machine will match. See the [rejection bound](../snr_screen/PROOF.md).",
        "",
        f"[Earlier Rust]({GIT}/tree/{study.OLD}) · "
        f"[Measured build]({GIT}/tree/{verify.REVISION}) · "
        "[Verification code](verify.py)",
        "",
        "CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, Linux x86-64.",
        "",
        *batches(stars, "known", verify.RUNS["known"], verify.JOBS["known"]),
        "",
        "Observation and label credits are in the [binary study](../keller_sample/README.md).",
    ]
    return "\n".join(lines) + "\n"
