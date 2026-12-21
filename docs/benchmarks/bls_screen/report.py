"""Render the clocks, control intervals, budget replay and recorded measurements."""

from docs.benchmarks.bls_screen import analysis, study, verify
from docs.benchmarks.keller_sample.verify import PROJECT


def bounds(x, digits=3):
    a, b, c = x
    return f"{a:.{digits}f} [{b:.{digits}f}–{c:.{digits}f}]"


def results(result):
    cost = result["costs"]
    rows = [
        "## What each pass cost",
        "",
        "All times sum individual searches across five runners, one logical CPU per star.",
        "Elapsed totals describe serial work. Peak RSS is the largest process measurement",
        "in the pass and includes verification. CPU and elapsed times exclude verification.",
        "",
        "| Implementation | Pass | CPU min | Elapsed min | Peak MiB |",
        "|---|---|---:|---:|---:|",
    ]
    for a, b in analysis.CHECKS.items():
        for name, key in (("Primary", a), ("Repeat", b)):
            rows.append(
                f"| {analysis.NAMES[a]} | {name} | {cost['cpu']['seconds'][key] / 60:.3f} | "
                f"{cost['wall']['seconds'][key] / 60:.3f} | {cost['peak'][key]:.1f} |"
            )
    rows.extend(
        [
            "",
            "### Where the primary CPU time went",
            "",
            "Read includes photometry and initial cuts. Grid includes model construction.",
            "Search includes the scope if enabled, the first maximum, mask and candidate.",
            "The two band columns exclude grid construction. Units are seconds.",
            "",
            "| Implementation | Read | Both grids | Short search | Long search |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for a in analysis.CHECKS:
        s = cost["cpu"]["components"][a]
        rows.append(
            f"| {analysis.NAMES[a]} | {s['read']:.3f} | {s['grid']:.3f} | "
            f"{s['short']:.3f} | {s['long']:.3f} |"
        )
    rows.extend(
        [
            "",
            "## Paired estimates",
            "",
            "Divide the baseline time by the new Rastropy time. The total ratio",
            "answers how long the complete sample took. The median gives equal",
            "weight to each star's ratio. The primary test uses total CPU time.",
            "Brackets give paired 95% bootstrap intervals over the same targets",
            "within each runner. The [rule](METHOD.md#timing-rule-and-fixed-budgets)",
            "withholds a claim unless both repeat checks stay within [0.95, 1.05].",
            "A withheld ratio remains available here for audit.",
            "",
            "| Clock | Statistic | Baseline | Baseline / Rastropy | Decision |",
            "|---|---|---|---:|---|",
        ]
    )
    for clock, label in (("cpu", "CPU"), ("wall", "Elapsed")):
        for k, stat in (("sum", "Total"), ("median", "Median")):
            for a in analysis.BASES:
                v = cost[clock][k]["scores"][a]
                rows.append(
                    f"| {label} | {stat} | {analysis.NAMES[a]} | "
                    f"{bounds(v['ratio'])} | {v['decision']} |"
                )
    rows.extend(
        [
            "",
            "### Primary divided by independent repeat",
            "",
            "| Clock | Statistic | Astropy | Earlier Rust | Rastropy |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for clock, label in (("cpu", "CPU"), ("wall", "Elapsed")):
        for k, stat in (("sum", "Total"), ("median", "Median")):
            tests = cost[clock][k]["controls"]
            fields = " | ".join(bounds(tests[a], 4) for a in analysis.CHECKS)
            rows.append(f"| {label} | {stat} | {fields} |")
    return rows


def replay(result):
    rows = [
        "## How many complete searches fit?",
        "",
        "Each cell gives **stars completed / first peaks matching the preferred",
        "reference / first peaks matching Keller alone**. A match is within",
        "one winning-band frequency step, before post-search cuts. The preferred",
        "[reference for Table A4](../keller_sample/METHOD.md) uses more precise",
        "periods where available. The budget replay stops at the first star",
        "that will not fit in the remaining time. No star is reordered or skipped.",
    ]
    for repeat, name in ((False, "Primary passes"), (True, "Independent repeats")):
        rows.extend(
            [
                "",
                f"### {name}",
                "",
                "| CPU minutes | Astropy | Earlier Rust | Rastropy |",
                "|---:|---:|---:|---:|",
            ]
        )
        for minute, by_arm in result["budgets"].items():
            cells = []
            for a, b in analysis.CHECKS.items():
                v = by_arm[b if repeat else a]
                cells.append(f"{v['hits']['n']} / {v['hits']['direct']} / {v['printed']['direct']}")
            rows.append(f"| {minute} | " + " | ".join(cells) + " |")
    return rows


def systems(result):
    rows = [
        "## Per-star measurements",
        "",
        "In budget order. Each timing cell shows primary / repeat CPU seconds.",
        "The linked records contain the per-band fields, timings and output",
        "fingerprints. [Original labels, cuts and aliases](../keller_sample/REPORT.md)",
        "are identical in these runs.",
        "",
        "| System | Epochs | Periods | Match | Astropy | Earlier Rust | Rastropy |",
        "|---|---:|---:|:---:|---:|---:|---:|",
    ]
    for i in result["order"]:
        r = result["systems"][i]
        link = f"[{r['name']}](screen{i:02d}.json)"
        trials = sum(r["grids"].values())
        matched = "Yes" if r["labels"][r["ref"]]["direct"] else "No"
        times = " | ".join(
            f"{r['cpu'][a] / 1e9:.2f} / {r['cpu'][b] / 1e9:.2f}" for a, b in analysis.CHECKS.items()
        )
        rows.append(f"| {link} | {r['n']} | {trials:,} | {matched} | {times} |")
    return rows


def machines(docs):
    rows = [
        "## Measurement records",
        "",
        "Each job built both locked release wheels and checked the installations,",
        "AVX2, FMA, the reference stack and pinned CPU. It ran a separate process",
        "for each visit. The logs and records preserve order, build and module",
        "hashes and timing components. Process IDs were not archived.",
        "",
        "| Runner | CPU model | Stars | Earlier native SHA-256 prefix | Current prefix |",
        "|---:|---|---:|---|---|",
    ]
    for i, job in enumerate(verify.JOBS):
        subset = docs[i :: study.SHARDS]
        model = subset[0]["host"]["model"]
        bins = subset[0]["binaries"]
        url = f"{PROJECT}/actions/runs/{verify.RUN}/job/{job}"
        rows.append(
            f"| [{i}]({url}) | {model} | {len(subset)} | "
            f"`{bins['preview']['native'][:12]}` | `{bins['current']['native'][:12]}` |"
        )
    return rows


def render(result, docs):
    intro = [
        "# Astropy and two Rust builds on the same 33 binaries",
        "",
        "[Overview](README.md) · [Plan](METHOD.md) · [Visit clocks](visits.csv) · "
        "[Budgets](budgets.csv) · [Audit](verify.py)",
        "",
        f"Astropy 7.2.4, [the earlier Rust implementation]({PROJECT}/tree/{study.PREVIEW}) and",
        f"[Rastropy with the new filter]({PROJECT}/tree/{verify.REVISION}) searched",
        "the same 428,950,215 trial periods per pass on public ZTF photometry.",
        "Both primary and repeat searches agree on all recorded scientific outputs.",
    ]
    groups = [intro, results(result), replay(result), systems(result), machines(docs)]
    return "\n\n".join("\n".join(g) for g in groups) + "\n"
