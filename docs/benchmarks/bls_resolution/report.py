"""Build an audit trail for each question using the measured calls and every label."""

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_resolution import analysis, study, verify
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.keller_sample.verify import PROJECT


def bounds(values, scale=1.0, digits=2):
    value, low, high = (x / scale for x in values)
    return f"{value:.{digits}f} [{low:.{digits}f}, {high:.{digits}f}]"


def movement(panel, metric):
    m = panel["changes"][metric]
    return [" · ".join(group) or "—" for group in (m["gained"], m["lost"])]


def science(s):
    primary = s["primary"]
    whole = s["all"]
    lines = [
        "# Searching more frequencies for 33 known eclipsing binaries",
        "",
        "[Study plan](METHOD.md) · [Predictions for each star](predictions.csv) · "
        "[All visits](visits.csv) · [Reading the charts](README.md)",
        "",
        "## Which published periods did the search recover?",
        "",
        "Keep the tolerance at one **original** frequency step. Select the first maximum "
        "using band order and interleaved frequency index. A matching later tie counts only "
        "in the separate tie column. The own-step test uses one step of the grid being tested.",
        "",
        "| Density | Trial periods across all 33 | First matches / 15 | More via ties | "
        "Own step / 15 | Changed eclipse mask / 15 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for q, r in primary.items():
        lines.append(
            f"| {q}× | {whole[q]['trials']:,} | **{r['match']}** | {r['tie_only']} "
            f"| {r['strict']} | {r['changed_mask']} |"
        )
    lines.extend(
        [
            "",
            "The primary group contains the 15 in-range systems in Keller Table 1. "
            "The comparison below names every change relative to the original grid.",
            "",
            "| Criterion | Grid | Gained | Lost |",
            "|---|---:|---|---|",
        ]
    )
    for key, name in (
        ("match", "First peak"),
        ("any_match", "Allowing equal maxima"),
        ("strict", "Own step"),
    ):
        for q in (2, 4):
            a, b = movement(primary[q], key)
            lines.append(f"| {name} | {q}× | {a} | {b} |")
    lines.extend(
        [
            "",
            "## What happened across all 33 binaries?",
            "",
            "The [previous label choices](../keller_sample/REPORT.md) apply throughout. "
            "Table A4 uses Burdge periods in seconds and the other targets use Keller periods "
            "as printed. This broader count includes systems outside the trial range. "
            "Passing a cut does not alter a period match.",
            "",
            "| Density | First / 33 | More via ties | Own step | Post cuts | Both cuts | "
            "Period changed | Mask changed | Mask changed at equal power |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for q, r in whole.items():
        lines.append(
            f"| {q}× | {r['match']} | {r['tie_only']} | {r['strict']} | {r['post']} | "
            f"{r['passed']} | {r['changed_period']} | {r['changed_mask']} | "
            f"{r['changed_at_equal_power']} |"
        )
    lines.extend(
        [
            "",
            "## Does the fitted eclipse predict later dimming?",
            "",
            "The period, center and width of the first peak define the window for "
            "**36,017 later observations**. The [phase "
            "test](README.md#test-a-prediction-in-later-observations) "
            "requires a one-sided phase fraction no greater "
            "than 1/1,980. All 99 predictions count. "
            "The later observations never affect which period or tied solution wins.",
            "",
            "| Grid | Supported / 33 | Also pass post cuts | Also pass both cuts | "
            "Also match a label | Post cuts and label |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for q, r in whole.items():
        lines.append(
            f"| {q}× | {r['supported']} | {r['supported_post']} | "
            f"{r['supported_selected']} | {r['supported_match']} | "
            f"{r['supported_post_match']} |"
        )
    lines.extend(
        [
            "",
            "Each unsupported prediction is assigned one reason, in the order shown.",
            "",
            "| Grid | Insufficient observations | Width invalid | Fewer than 5 inside or outside | "
            "No positive rank sum | Too much phase at least as strong |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for q, r in whole.items():
        reasons = r["reasons"]
        early = sum(reasons.get(k, 0) for k in ("too few", "no r"))
        fields = [early] + [
            reasons.get(k, 0) for k in ("duration", "coverage", "direction", "phase fraction")
        ]
        require(sum(fields) + r["supported"] == r["n"], "phase outcomes")
        lines.append(f"| {q}× | " + " | ".join(map(str, fields)) + " |")
    lines.extend(
        [
            "",
            "The phase test assumes a uniform relative phase. Cadence, timing drift, "
            "photometry, missing faint detections and selection can all change the result. "
            "Failure to pass does not exclude a real eclipse. These 33 labeled targets cannot "
            "measure a survey false-alarm rate or establish completeness.",
        ]
    )
    return lines


def target_table(rows):
    lines = [
        "",
        "## Results by star",
        "",
        "Each cell gives the distance of the first peak from its reference in original "
        "frequency steps. **Bold** denotes a direct match. A dagger marks a miss with a "
        "matching equally high peak. An asterisk marks a change in which discovery "
        "observations are inside the fitted window. The last column lists grids with "
        "support on later data. The CSV retains full precision and the exact phase lengths.",
        "",
        "| Table | Target | Epochs, early / later | Original | Twice | Fourfold | Later support |",
        "|---|---|---:|---:|---:|---:|---|",
    ]

    def cell(f):
        x = f["first"]["steps"]
        text = f"{x:.4f}" if x < 10 else f"{x:,.1f}"
        if f["match"]:
            text = f"**{text}**"
        elif f["any_match"]:
            text += "†"
        if f["changed_mask"]:
            text += r"\*"
        return text

    for row in rows:
        fits = row["fits"]
        values = " | ".join(map(cell, fits.values()))
        support = ", ".join(f"{q}×" for q, f in fits.items() if f["supported"]) or "—"
        lines.append(
            f"| {row['table']} | {row['name'].replace('_', ' ')} | {row['n']} / "
            f"{row['n_later']} | {values} | {support} |"
        )
    return lines


def budget(r):
    lines = [
        "",
        "## Did four times the frequency density fit the original budget?",
        "",
        "Astropy measured the original grid. Rastropy measured all four interleaved subsets. "
        "The middle density uses two of those subsets and has no independent timing. "
        "Subtract each fine run from the corresponding original run. "
        "Positive minutes mean time left. For equal amounts of work see the "
        "[separate three-way comparison](../bls_screen/REPORT.md).",
        "",
        "| Clock | Astropy 1×, min | Rastropy 4×, min | Minutes left [95%] | "
        "Repeat left | Decision |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for clock, label in (("cpu", "CPU"), ("wall", "Elapsed")):
        b = r["budget"][clock]
        times = b["total"]
        lines.append(
            f"| {label} | {times['stock'] / analysis.MINUTE:.2f} | "
            f"{times['rust'] / analysis.MINUTE:.2f} | {bounds(b['delta'])} | "
            f"{b['repeat']:.2f} | {b['verdict']} |"
        )
    lines.extend(
        [
            "",
            "The 95% intervals resample 11 whole runner partitions in matched sets "
            "of three stars, 10,000 times. Both primary-to-repeat intervals must lie in "
            "[0.95, 1.05] on each clock. A failed check withholds the verdict for that clock. "
            "A positive lower endpoint and enough time on the repeat are required to claim "
            "the search fits. Other limits are in the [timing protocol](METHOD.md).",
            "",
            "| Implementation and grid | Repeat CPU min | CPU ratio [95%] | Repeat elapsed min | "
            "Elapsed ratio [95%] | Peak MiB, either run |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for a, b, label in (("stock", "control", "Astropy 1×"), ("rust", "repeat", "Rastropy 4×")):
        fields = [label]
        for clock in ("cpu", "wall"):
            cost = r["budget"][clock]
            fields.extend(
                [f"{cost['total'][b] / analysis.MINUTE:.2f}", bounds(cost["controls"][a], digits=3)]
            )
        fields.append(f"{max(r['rss'][a], r['rss'][b]) / 1024:.1f}")
        lines.append("| " + " | ".join(fields) + " |")
    lines.extend(
        [
            "",
            "The clocks sum CSV input, initial cuts, grid and model preparation, "
            "the search with scope and mask, and candidate selection. Process startup, imports, "
            "hashing, additional verification, archive downloads and validation on later data "
            "are outside these clocks. Peak process memory includes checks. "
            "Elapsed time sums visits even when partitions run concurrently. The additional "
            "Astropy validation visit for each star is excluded from both budgets.",
        ]
    )
    return lines


def jobs(r, docs):
    a = r["audit"]
    lines = [
        "",
        "## Reproduction records",
        "",
        f"Each of the 264 subsets has an Astropy comparison. Per complete fine search, "
        f"Rastropy handled {264 - a['delegated']} calls and delegated {a['delegated']} to Astropy. "
        f"The records include {a['maxima']:,} subset maxima and {a['no_fit']:,} trials "
        "without a valid fit. The checks include input and model state, array layout "
        "and content, every equal maximum and its mask, the first candidate, call routing "
        "and restoration of the original bindings. The [no-fit "
        "rule](../eclipse_selection/completion/README.md) "
        "compares all defined fields.",
        "",
        f"[Measurement source]({PROJECT}/tree/{verify.REVISION}) · "
        f"[Public wheel]({PROJECT}/releases/tag/preview-20261221-b6811fd) · "
        f"[All jobs]({PROJECT}/actions/runs/{verify.RUN})",
        "",
        "| Partition | Runner CPU | Per-target records |",
        "|---|---|---|",
    ]
    for i, job in enumerate(verify.JOBS):
        host = docs[i]["host"]["model"]
        reports = ", ".join(
            f"[{d['name']}](density{d['index']:02d}.json)" for d in docs[i :: study.PARTS]
        )
        lines.append(
            f"| [{i}]({PROJECT}/actions/runs/{verify.RUN}/job/{job}) | {host} | {reports} |"
        )
    return lines


def render(result, docs):
    limits = {f"{k}×": v for k, v in result["science"]["all"].items()}
    lines = (
        science(result["science"])
        + ["", *phase_coverage.explanation(limits), ""]
        + target_table(result["rows"])
        + budget(result)
        + jobs(result, docs)
    )
    return "\n".join(lines) + "\n"
