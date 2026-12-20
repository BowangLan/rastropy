"""Render recovery counts, budget replays, control intervals and per-star diagnostics."""

from docs.benchmarks.keller_sample.analysis import ARMS, CLOCKS, HOURS, NS_PER_HOUR, SHARDS
from docs.benchmarks.keller_sample.verify import JOBS, PROJECT, REVISION, RUN

NAMES = {
    "stock": "Astropy",
    "control": "Astropy repeat",
    "rust": "Rastropy",
    "repeat": "Rastropy repeat",
}
SAMPLES = {
    "1_keller": "Table 1",
    "bounded": "Table 1 in range",
    "A3_keller": "A3",
    "A4_burdge": "A4, Burdge periods",
    "A4_keller": "A4, Keller periods",
    "A3_burdge": "A3, Burdge subset",
    "all_burdge": "All Burdge references",
    "all_keller": "All Keller references",
    "all": "Combined for budgets",
}


def fmt(values):
    a, low, high = values
    return f"{a:.3f} [{low:.3f}, {high:.3f}]"


def note(x):
    return str(x) if x else "—"


def yes(x):
    return "yes" if x else "no"


def target_link(r):
    return f"[{r['name'].replace('_', ' ')}](target{r['index']:02d}.json)"


def recovery_table(summary):
    out = [
        "# Which periods came back?",
        "",
        "[Findings](README.md) · [Prespecified method](METHOD.md) · "
        "[Exploratory diagnostics](INTERPRETATION.md) · [Verifier](verify.py)",
        "",
        "One global maximum per target. The first maximum wins ties. Direct matches need "
        "a frequency within one step of the published frequency. The 2f and 4f columns "
        "apply the same tolerance to those multiples of the frequency. They are separate "
        "from direct matches. Misses satisfy none of those three checks. The last column "
        "counts first-peak failures with an equal maximum inside the direct tolerance.",
        "",
        "| Sample | Targets | In range | Direct | 2f | 4f | Misses | Other tie matches |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, name in SAMPLES.items():
        d = summary["recovery"][key]
        out.append(
            f"| {name} | {d['n']} | {d['in_band']} | {d['direct']} | {d['twice']} | "
            f"{d['four']} | {d['missed']} | {d['other_tied']} |"
        )
    out.extend(
        [
            "",
            "The rows overlap. Do not sum them. Table 1 and A3 use Keller periods. "
            "A4 uses Burdge orbital periods for its main test. The combined budget view "
            "uses these same three choices. All 33 positions were supplied, including "
            "the six A4 systems absent from the original input catalog.",
            "",
            "## Selection",
            "",
            "We searched every target even if it failed a cut. Before and After count "
            "the stars passing each group of cuts in isolation. Both counts their "
            "intersection. The last three columns restrict the counts to direct matches.",
            "",
            "| Sample | Before | After | Both | Matched with both | Matched after only "
            "| Additional matches |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key in ("1_keller", "A3_keller", "A4_burdge", "all"):
        d = summary["recovery"][key]
        out.append(
            f"| {SAMPLES[key]} | {d['pre']} | {d['post']} | {d['both']} | "
            f"{d['kept']} | {d['relaxed']} | {d['gained']} |"
        )
    return out


def timing(summary):
    out = [
        "",
        "## Same two grids, one logical CPU per search",
        "",
        "Times are totals in seconds, accumulated across 33 targets on five runners. "
        "CPU measures processing time. Wall measures elapsed time summed over individual "
        "searches. Neither is the total duration of the parallel experiment. "
        "Peak memory includes verification in each worker.",
        "",
        "| Clock | Astropy | Astropy repeat | Rastropy | Rastropy repeat | Saved |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for clock in CLOCKS:
        result = summary["costs"][clock]
        values = " | ".join(f"{result['seconds'][k]:,.2f}" for k in ARMS)
        out.append(f"| {clock.upper()} | {values} | {result['saved']:,.2f} |")
    rss = " | ".join(f"{summary['costs']['peak'][k]:,.1f}" for k in ARMS)
    out.extend(
        [
            f"| Max RSS, MiB | {rss} | — |",
            "",
            "The ratio of sums describes this batch. The median describes a typical "
            "paired ratio among these 33 systems. Controls divide each implementation's "
            "first time by its own repeat. Intervals resample 10,000 sets of complete "
            "targets within runner. Only qualified rows support a speed claim. Raw "
            "ratios remain visible when the repeat interval extends outside 0.95–1.05.",
            "",
            "| Clock | Statistic | Astropy / Rastropy | Astropy control | "
            "Rastropy control | Decision |",
            "|---|---|---:|---:|---:|---|",
        ]
    )
    for clock in CLOCKS:
        for kind, label in (("sum", "Ratio of sums"), ("median", "Median of ratios")):
            row = summary["costs"][clock][kind]
            checks = row["checks"]
            out.append(
                f"| {clock.upper()} | {label} | {fmt(row['ratio'])} | "
                f"{fmt(checks['stock'])} | {fmt(checks['rust'])} | {row['decision']} |"
            )
    return out


def replay(summary):
    out = [
        "",
        "## How far can one CPU get?",
        "",
        "Keep the same seeded order and stop before the next complete target exceeds "
        "the budget. No star is skipped. Matched uses the combined references with "
        "no cuts. The last column gives the same direct match test using only the "
        "printed Keller values, including A4. The survey population and the cost "
        "of selecting, downloading and vetting these candidates are outside this replay.",
        "",
        "| Core-hours | Run | Used, h | Searched | Matched | Matched with both cuts "
        "| Matched after only | Printed only |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]
    for h in HOURS:
        for k in ARMS:
            row = summary["budgets"][str(h)][k]
            hits = row["hits"]
            out.append(
                f"| {h} | {NAMES[k]} | {row['ns'] / NS_PER_HOUR:.3f} | {hits['n']} | "
                f"{hits['direct']} | {hits['kept']} | {hits['relaxed']} | "
                f"{row['printed']['direct']} |"
            )
    rows = summary["systems"]
    names = ", ".join(rows[i]["name"].replace("_", " ") for i in summary["order"])
    return out + ["", f"Target order was {names}."]


def stars(rows):
    out = [
        "",
        "## Every first peak",
        "",
        "Periods are in days. Steps is the absolute offset in units of the winning "
        "band's frequency step. The nearest equal maximum can be the first one. "
        "Matching masks count the tied periods with the same in-eclipse measurements "
        "as the first peak, including that peak. Each target links to its record.",
        "",
        "| Target | Table | Reference | First peak | Steps | Nearest tie, steps | "
        "Matching masks / maxima | Match, f | Cuts failed |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        d = r["labels"][r["ref"]]
        reasons = r["reasons"]
        failed = ", ".join([*reasons["pre"], *reasons["post"]]) or "—"
        same = sum(t["same"] for t in r["ties"])
        out.append(
            f"| {target_link(r)} | {r['table']} | {d['period']:.10f} | {r['peak']['days']:.10f} "
            f"| {d['steps'][0]:,.3f} | {d['closest_equal'][0]:,.3f} | {same}/{len(r['ties'])} "
            f"| {note(d['harmonic'])} | {failed} |"
        )
    out.extend(
        [
            "",
            "## What can rounding explain?",
            "",
            "These are [exploratory diagnostics](INTERPRETATION.md). The nearest of "
            "the three frequency multiples is chosen separately for each published "
            "period only to describe the offset. The best possible offset allows half "
            "a unit in the last printed digit. Drift is measured in fitted eclipse "
            "durations at that multiple using the original label. A large drift or a "
            "small residual cannot establish the physical interpretation of an event.",
            "",
            "| Target | Label | Printed period | Nearest f | Offset, steps | "
            "Best possible, steps | Within one after rounding? | Drift, widths |",
            "|---|---|---:|---:|---:|---:|---|---:|",
        ]
    )
    for r in rows:
        for key in ("keller", "burdge"):
            if key not in r["labels"]:
                continue
            d = r["labels"][key]
            near = min(range(3), key=d["steps"].__getitem__)
            alt = d["diagnostics"][near]
            unit = "s" if key == "burdge" else "d"
            out.append(
                f"| {target_link(r)} | {key.title()} | {d['printed']} {unit} | {alt['k']} | "
                f"{d['steps'][near]:,.3f} | {alt['minimum']:,.3f} | "
                f"{yes(alt['within_rounding'])} | {alt['widths']:,.3f} |"
            )
    return out


def per_target(rows):
    out = [
        "",
        "## Timing records",
        "",
        "Within each pair the first number is the primary run and the second is "
        "an independent repeat. Times are seconds. MiB is the largest resident "
        "set among that implementation's two processes. Trial counts sum both grids.",
        "",
        "| Target | Epochs | Periods | Astropy CPU | Rastropy CPU | Astropy wall | "
        "Rastropy wall | Peak MiB, Astropy / Rastropy |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        pairs = []
        for clock in ("cpu", "wall"):
            for a, b in (("stock", "control"), ("rust", "repeat")):
                pairs.append(f"{r[clock][a] / 1e9:.2f} / {r[clock][b] / 1e9:.2f}")
        m = r["mib"]
        peaks = f"{max(m['stock'], m['control']):.1f} / {max(m['rust'], m['repeat']):.1f}"
        out.append(
            f"| {target_link(r)} | {r['n']} | {sum(r['grids'].values()):,} | "
            f"{' | '.join(pairs)} | {peaks} |"
        )
    runs = " · ".join(
        f"[Runner {i + 1}]({PROJECT}/actions/runs/{RUN}/job/{JOBS[i]})" for i in range(SHARDS)
    )
    return out + ["", f"[Source revision]({PROJECT}/tree/{REVISION}) · {runs}"]


def render(summary):
    rows = summary["systems"]
    sections = (
        recovery_table(summary),
        timing(summary),
        replay(summary),
        stars(rows),
        per_target(rows),
    )
    return "\n".join(line for part in sections for line in part) + "\n"
