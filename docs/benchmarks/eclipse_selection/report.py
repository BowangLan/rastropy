"""Render selection, time, dispatch, follow-up and coverage from the same paired rows."""

from docs.benchmarks.eclipse_selection import analysis as a
from docs.benchmarks.eclipse_selection import signals, verify
from docs.benchmarks.eclipse_selection.completion import prefix

PROJECT = "https://github.com/BowangLan/rastropy"
LABELS = {
    "observed": "Observed",
    "shuffled": "Shuffled",
    "depth2": "2×",
    "depth4": "4×",
    "depth8": "8×",
    "limit4": "4× with limit",
}
POLICIES = {"screen": "Screened", "all": "Full", "extra": "Additional"}


def mins(row, arm, clock):
    return row[f"{arm}_{clock}_ns"] / 60_000_000_000


def bounds(g):
    return f"{100 * g['rate']:.2f} [{100 * g['low']:.2f}, {100 * g['high']:.2f}]"


def recovered(cases):
    lines = [
        "## How many injected eclipses passed?",
        "",
        "Each depth uses **the same 64 stars**. Depth is a multiple of the",
        "star's median discovery magnitude error. The screen runs on each",
        "modified light curve. Full search keeps every eligible source.",
        "A recovery requires the first maximum within one winning-band",
        "frequency step of the injection and all post-search cuts. The",
        "increment equals extra recoveries divided by 64, in percentage",
        "points. Brackets show the [paired 95% bootstrap interval](ANALYSIS.md).",
        "",
        "| Depth | Screened hits | Full hits | Extra hits | Gain, "
        "points | Extra searches | Extra Rust scope CPU min |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for case in signals.DEPTH:
        c = cases[case]
        x, y, z = (c["strategies"][k] for k in a.STRATEGIES)
        lines.append(
            f"| {LABELS[case]} | {x['hits']} | {y['hits']} | {z['hits']} | {bounds(c['gain'])} | "
            f"{z['searches']} | {mins(z, 'rust', 'cpu'):.2f} |"
        )
    lines.extend(
        [
            "",
            "A zero gain in the sample cannot exclude a gain elsewhere. The",
            "bootstrap resamples these stars and cannot invent unseen outcomes.",
            "The last row is a sensitivity check. Keep it separate from the",
            "three principal depths and from unaltered measurements.",
            "",
            "### First peak and alternative periods",
            "",
            "Count within one step before the post-search cuts. An alternative tie",
            "is counted only if the first maximum missed. Harmonics and alternate",
            "ties never change the primary outcome. All counts are over 64 sources.",
            "",
            "| Depth | Direct | Direct but rejected | Only "
            "a tie matched | Half period | Double period |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for case in signals.DEPTH:
        s = cases[case]
        full = s["strategies"]["all"]
        lines.append(
            f"| {LABELS[case]} | {full['raw']} | {full['raw'] - full['hits']} | "
            f"{s['tied_only']} | {s['half']} | {s['double']} |"
        )
    return lines


def follow(cases, rows):
    lines = [
        "## Does the phase predict a later dip?",
        "",
        "The 54,190 later measurements did not enter the search. Keep the",
        "fitted period, duration, center and discovery time origin fixed.",
        "Require a fainter in-window rank sum, at least five observations",
        "on each side of the mask and rotation tail area ≤ 0.05/64.",
        "[Exact phase test](METHOD.md#fixed-phase-in-later-observations).",
        "",
        "Each cell gives **candidates / candidates with later phase support**.",
        "For real and shuffled data a candidate is any lead passing the",
        "post-search cuts. For injections it must also match the injected",
        "period. The last column counts *all* post-search leads without",
        "requiring the correct period.",
        "",
        "| Data | Screened | Full | Additional | All full-search leads |",
        "|---|---:|---:|---:|---:|",
    ]
    for case, item in cases.items():
        s = item["strategies"]
        cells = " | ".join(f"{s[k]['hits']} / {s[k]['confirmed']}" for k in a.STRATEGIES)
        lines.append(f"| {LABELS[case]} | {cells} | {s['all']['peaks']} |")
    lines.extend(
        [
            "",
            "### How often could the phase check have worked?",
            "",
            "We added this [diagnostic](../PHASE.md) after investigating a separate "
            "[33-binary sample](../eclipse_update/README.md). It leaves the pass rule "
            "and recovery scores unchanged. Consider only candidates from the full "
            "search, with the correct period also required for injections. Too few "
            "dates can rule out a pass. So can the spacing of those dates, if more than "
            "1/1,280 of all window positions select the identical observations. A pass "
            "being possible says nothing about its likelihood.",
            "",
            "| Data | Candidates | Missing or insufficient coverage | Ruled out by timing | "
            "Pass possible | Passed |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for case, item in cases.items():
        active = [r for r in rows if r["case"] == case and r["hit"]]
        insufficient = sum(r["limit_reason"] in ("window", "coverage") for r in active)
        limited = sum(r["limit_reason"] == "timing" for r in active)
        possible = sum(r["threshold_attainable"] for r in active)
        passed = item["strategies"]["all"]["confirmed"]
        a.require(
            insufficient + limited + possible == len(active) and passed <= possible,
            "phase coverage",
        )
        lines.append(
            f"| {LABELS[case]} | {len(active)} | {insufficient} | {limited} | {possible} "
            f"| {passed} |"
        )
    lines.extend(
        [
            "",
            "One shuffle per star preserves the observing times, marginal",
            "brightness and filter membership. It can disrupt correlated noise.",
            "The unaltered sources have unknown truth. Neither sample establishes",
            "a false-positive rate. Phase support is conditional on a random",
            "phase origin, which can be compromised by seasonal aliases.",
            "",
            "### Leads in the unaltered measurements and the shuffle",
            "",
            "A dash in the tail column means insufficient counts or no positive",
            "rank excess. Later support uses the exact fraction, before rounding.",
            "",
            "| Data | Gaia DR2 source | Passes screen | Days | "
            "First mask size | Later mask size | Tail | Support |",
            "|---|---|:---:|---:|---:|---:|---:|:---:|",
        ]
    )
    for row in rows:
        if row["case"] in signals.DEPTH or not row["post"]:
            continue
        tail = "—" if row["phase_tail"] is None else f"{row['phase_tail']:.6g}"
        passed = "Yes" if row["passes"] else "No"
        support = "Yes" if row["confirmed"] else "No"
        lines.append(
            f"| {LABELS[row['case']]} | `{row['source']}` | {passed} | {row['days']:.10f} | "
            f"{row['in_transit']} | {row['phase_inside']} | {tail} | {support} |"
        )
    return lines


def gates(cases):
    lines = [
        "## Where initial cuts remove sources",
        "",
        "Cumulative counts from 64 through the minimum sampling",
        "requirement, variance ratio ≥ 1.5, positive skew and at least five",
        "faint measurements. The final column counts multiple **global**",
        "maximum periods, including ties across bands, over all searches.",
        "",
        "| Data | Eligible | Variance | Skew | Faint epochs | Tied peaks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for case, item in cases.items():
        tests = " | ".join(map(str, item["gates"]))
        lines.append(f"| {LABELS[case]} | {tests} | {item['tied']} |")
    lines.extend(
        [
            "",
            "### Rejected first peaks",
            "",
            "These failure reasons can overlap. Duration exceeds half a period,",
            "the fitted period lies within a veto interval around 0.02 or 0.1 days,",
            "or fewer than five observations fall in the fitted transit window.",
            "",
            "| Data | Any rejection | Duration | Veto | Membership |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for case, item in cases.items():
        r = item["rejections"]
        failed = item["gates"][0] - item["strategies"]["all"]["peaks"]
        lines.append(
            f"| {LABELS[case]} | {failed} | {r['duration']} | {r['veto']} | {r['membership']} |"
        )
    return lines


def subgroups(cases):
    lines = [
        "## Which signals have enough coverage?",
        "",
        "The first four rows split by injected period band and duration.",
        "The last three split the same sources by the number of discovery",
        "exposures touched by the injected eclipse, counting even partial",
        "overlap before any magnitude limit. Each cell gives **screened",
        "recoveries / full recoveries / full recoveries with later support**.",
        "",
        "| Assigned group or exposures | Stars | 2× | 4× | 8× | 4× with limit |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, group in cases["depth2"]["strata"].items():
        cells = []
        for case in signals.DEPTH:
            s = cases[case]["strata"][key]
            cells.append(f"{s['screened']} / {s['hits']} / {s['confirmed']}")
        lines.append(f"| {key} | {group['n']} | " + " | ".join(cells) + " |")
    return lines


def limits(result):
    rows = result["cases"]["limit4"]
    lines = [
        "## What if faint eclipses go undetected?",
        "",
        f"The hard cutoff at 4× removes {rows['lost']:,} discovery and",
        f"{rows['lost_later']:,} later measurements. These are affected",
        "exposures fainter than the reported limiting magnitude after",
        "injection. This is a sensitivity test. It assumes a sharp detection",
        "threshold and unchanged measurement errors.",
        "",
        "Changes relative to the same star in the ordinary 4× injection.",
        "Parentheses list zero-based source indices in [the sample](selection.json).",
        "",
        "| Outcome | Lost | Gained |",
        "|---|---:|---:|",
    ]

    def show(ids):
        return f"{len(ids)} (" + ", ".join(map(str, ids)) + ")" if ids else "0"

    labels = dict(
        eligible="Eligible",
        passes="Passed screen",
        hit="Recovered",
        screened="Recovered after screening",
        confirmed="Recovered with later support",
    )
    for key, items in result["sensitivity"].items():
        lines.append(f"| {labels[key]} | {show(items['lost'])} | {show(items['gained'])} |")
    return lines


def timing(cases):
    lines = [
        "## What do the extra searches cost?",
        "",
        "Sum recorded minutes for the same star and scenario across the",
        "relevant visits. The screened and full strategies reuse the same",
        "measurement for common stars. Additional is the cost of sources",
        "that were eligible but failed at least one initial gate.",
        "Each cell shows **CPU / elapsed minutes**. The sums include grid",
        "and model construction, both scope entries, searches, candidate",
        "and mask extraction and both restorations. They exclude I/O,",
        "simulation, verification and follow-up. The public Rastropy",
        "scope includes every fallback. These single visits give costs",
        "for the recorded sample, without stable speedup estimates.",
        "",
        "| Data | Policy | Searches | Periods | Astropy min | Rastropy min |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for case, entry in cases.items():
        for key, s in entry["strategies"].items():
            times = " | ".join(
                f"{mins(s, arm, 'cpu'):.2f} / {mins(s, arm, 'wall'):.2f}"
                for arm in ("stock", "rust")
            )
            lines.append(
                f"| {LABELS[case]} | {POLICIES[key]} | "
                f"{s['searches']} | {s['periods']:,} | {times} |"
            )
    lines.extend(
        [
            "",
            "### Largest measured process",
            "",
            "Peak resident memory in MiB across full searches. Includes",
            "preparation, allocation and verification of complete results",
            "and tied masks. This can exceed the memory needed just to fit.",
            "",
            "| Data | Astropy | Rastropy |",
            "|---|---:|---:|",
        ]
    )
    for case, entry in cases.items():
        s = entry["strategies"]["all"]
        lines.append(
            f"| {LABELS[case]} | {s['stock_kib'] / 1024:.1f} | {s['rust_kib'] / 1024:.1f} |"
        )
    return lines


def parity(bands, counts):
    by_case = {c: [q for q in bands if q["case"] == c] for c in signals.CASES}
    first = [b for b in bands if not b["supplemental"]]
    later = [b for b in bands if b["supplemental"]]
    pairs = counts["pairs"] - counts["supplementary"]
    lines = [
        "## Where did Rust run?",
        "",
        f"The original native-only attempt produced {pairs} paired records",
        f"including {len(first)} complete band comparisons. It did not",
        "complete the registered experiment. The [amendment](completion/README.md)",
        f"retains those records and uses {counts['supplementary']} new pairs",
        f"for the missing scenarios ({len(later)} bands).",
        f"There are {counts['unpaired']} unpaired visits excluded from all costs.",
        "",
        f"Across {counts['eligible']} matched two-band searches, the scope used",
        f"Rust on {counts['native']} bands ({counts['native_periods']:,} periods)",
        f"and Astropy on {counts['delegated']} ({counts['delegated_periods']:,}",
        f"periods). There were {counts['no_fit']:,} individual no-fit trials.",
        "The original Astropy call has undefined values in six fields on",
        "those trials. The comparison preserves each period, power and",
        "no-fit index, and checks only the defined values of the other fields.",
        "No result from delegation is evidence about the Rust arithmetic.",
        "",
        "| Data | Rust bands | Delegated bands | Periods sent to Astropy | No-fit trials |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, rows in by_case.items():
        back = [b for b in rows if b["route"] == "Astropy"]
        fields = sum(b["periods"] for b in back)
        lines.append(
            f"| {LABELS[key]} | {len(rows) - len(back)} | {len(back)} | "
            f"{fields:,} | {counts_by_case(rows):,} |"
        )
    return lines


def counts_by_case(rows):
    return sum(b["no_fit"] for b in rows)


def jobs(rows):
    reg = verify.registry()
    records = []
    for key, d in sorted(reg["cohorts"].items()):
        records.append((f"Group {key}", f"cohort{key}.json", verify.RUN, d))
    for key, d in sorted(prefix.REGISTER.items()):
        records.append((f"Group {key} prefix", f"completion/cohort{key}.jsonl", verify.RUN, d))
    for key, d in sorted(reg["supplement"].items()):
        records.append((f"Source {key} completion", f"finish{key}.json", d["run"], d))
    lines = [
        "## Recorded jobs",
        "",
        "The [index](records.json) and [interruption record](completion/interrupted.json)",
        "pin the digests. Each job used a single logical CPU. No pair",
        "combines a clock from one job with a clock from another.",
        "",
        "| File | Pairs | Eligible | Hosted job |",
        "|---|---:|---:|---|",
    ]
    for label, path, run, d in records:
        used = [r for r in rows if r["job"] == d["job"]]
        n = sum(r["eligible"] for r in used)
        url = f"{PROJECT}/actions/runs/{run}/job/{d['job']}"
        lines.append(f"| [{label}]({path}) | {len(used)} | {n} | [{d['job']}]({url}) |")
    return lines


def render(result, rows, bands, counts):
    intro = [
        "# Searching beyond the variability screen",
        "",
        "[Overview](README.md) · [Study plan](METHOD.md) · [Reporting choices](ANALYSIS.md) ·",
        "[Every source and scenario](stars.csv) · [Per-band timings and routes](bands.csv)",
        "",
        "We tested all eligible cases in both Astropy and the public Rastropy",
        "scope, retaining the same scientific decisions. The conclusions are",
        "conditional on these positions, observations and idealized injections.",
        "Read [the limits and data credits](METHOD.md) before interpreting the counts.",
    ]
    cases = result["cases"]
    sections = [
        intro,
        recovered(cases),
        follow(cases, rows),
        gates(cases),
        subgroups(cases),
        limits(result),
        timing(cases),
        parity(bands, counts),
        jobs(rows),
    ]
    return "\n\n".join("\n".join(s) for s in sections) + "\n"
