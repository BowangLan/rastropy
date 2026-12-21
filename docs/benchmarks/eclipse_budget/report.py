"""The fixed budget comparison, both clocks, repeated measurements and provenance."""

from docs.benchmarks.eclipse_budget import analysis, study, verify
from docs.benchmarks.keller_sample.verify import PROJECT

CLOCK = {"cpu": "CPU", "wall": "Elapsed"}
STRATEGY = {"all": "All 64", "screen": "Screened 7"}
METHOD = {"stock": "Astropy", "rust": "Rastropy"}


def label(key):
    method, policy, *_ = key.split("_")
    return f"{METHOD[method]} · {STRATEGY[policy]}"


def limits(estimate, n=3, scale=1):
    return " to ".join(f"{v / scale:.{n}f}" for v in estimate[1:])


def budget(result):
    rows = [
        "## Can the seven-star budget cover all 64?",
        "",
        "Subtract Rastropy on 64 stars from Astropy on the seven stars passing the cuts.",
        "A positive value means minutes left over. Each row uses the totals for the",
        "same eight groups per implementation. The two searches do different work.",
        "",
        "| Minutes | Astropy on 7 | Rastropy on 64 | Left | 95% interval | Repeat left | Verdict |",
        "|---|---:|---:|---:|---|---:|---|",
    ]
    for clock in analysis.CLOCKS:
        r = result[clock]
        margin = r["budget"]
        a, b = (r["sums"][arm]["work"] / analysis.MINUTE for arm in ("stock_screen", "rust_all"))
        rows.append(
            f"| {CLOCK[clock]} | {a:.3f} | {b:.3f} | {margin['saving'][0] / 60:+.3f} | "
            f"{limits(margin['saving'], scale=60)} | {margin['repeat'] / 60:+.3f} | "
            f"{margin['decision']} |"
        )
    rows.extend(
        [
            "",
            "The primary decision uses process CPU time. Elapsed totals add the eight",
            "sequential costs, even though the runners could overlap. Both exclude",
            "the explicit verification intervals. See the "
            "[decision rule](METHOD.md#claims-and-checks).",
            "",
            "## Which stars would need attention?",
            "",
            "A lead passes the post-search cuts. Neither its classification nor its",
            "period has been confirmed. Both solvers wrote identical CSVs for each policy.",
            "",
            "| Selection | Read | Searched | Leads | Periods | "
            "No fit | Bands delegated | Periods in those bands |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key in analysis.STRATEGIES:
        c = result["counts"][key]
        rows.append(
            f"| [{STRATEGY[key]}](observed-{key}.csv) | {c['examined']} | {c['searched']} | "
            f"{c['leads']} | {c['periods']:,} | {c['no_fit']:,} | {c['delegated']} | "
            f"{c['delegated_periods']:,} |"
        )
    rows += [
        "",
        "Per pass, each selected star has a short and a long search. A single trial",
        "without a valid fit delegates the whole affected band to Astropy. Its cost",
        "is included. All seven shared stars have identical results across strategies.",
        "The linked CSVs restore the original sample order. Keep source IDs as strings.",
        "",
        "### Leads for visual inspection",
        "",
        "| Gaia DR2 | Passed screen | Epochs | Minutes per "
        "orbit | Depth (mag) | In window | Equal maxima |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for star in result["stars"]:
        if star["status"] == "lead":
            rows.append(
                f"| `{star['source']}` | "
                f"{'Yes' if star['selected'] else 'No'} | {star['epochs']} | "
                f"{1440 * star['days']:.7f} | {star['depth_mag']:.5f} | "
                f"{star['in_transit']} | {star['maxima']:,} |"
            )
    if result["counts"]["all"]["leads"] == 0:
        rows[-3:] = ["No source passed the post-search tests."]
    for name, phase in result["follow_up"].items():
        verdict = "passed" if phase["supported"] else "failed"
        tail = phase["tail"]
        strength = (
            "No positive rank excess with sufficient coverage."
            if tail is None
            else f"{100 * tail:.2f}% of phase shifts matched or exceeded the dimming score."
        )
        rows.extend(
            [
                "",
                "The [separate phase check]"
                "(../eclipse_selection/REPORT.md#does-the-phase-predict-a-later-dip)"
                f" for `{name}` used {phase['n']:,} later measurements,",
                f"with {phase['inside']:,} in the predicted window. {strength}",
                f"The lead {verdict} the 1 in 1,280 threshold. "
                "This check ran outside the timing intervals.",
            ]
        )
    return rows


def same_work(result):
    rows = [
        "## How much faster is the same search?",
        "",
        "Each ratio divides the sum of Astropy times by the sum of Rastropy times.",
        "The repeat uses the second observations. The estimates are shown even",
        "when repeat variation precludes a claim.",
        "",
        "| Clock | Selection | Astropy min | Rastropy "
        "min | Ratio | 95% interval | Repeat | Decision |",
        "|---|---|---:|---:|---:|---|---:|---|",
    ]
    for clock in analysis.CLOCKS:
        r = result[clock]
        for key in analysis.STRATEGIES:
            t = r["policies"][key]
            a, b = (r["sums"][m + "_" + key]["work"] / analysis.MINUTE for m in analysis.METHODS)
            rows.append(
                f"| {CLOCK[clock]} | {STRATEGY[key]} | {a:.3f} | {b:.3f} | "
                f"{t['ratio'][0]:.3f} | {limits(t['ratio'])} | {t['repeat']:.3f} | "
                f"{t['decision']} |"
            )
    rows += [
        "",
        "### Did the repeats agree?",
        "",
        "Each control divides the primary sum by its own repeat sum. Resample",
        "whole runner batches together, 10,000 times. A comparison needs the two",
        "control intervals to stay within 0.95 to 1.05 on that clock. The intervals",
        "represent only the observed batch mix. All decisions use unrounded values.",
        "",
        "| Method | CPU ratio | 95% interval | Check | Elapsed ratio | 95% interval | Check |",
        "|---|---:|---|---|---:|---|---|",
    ]
    for key in study.POLICIES:
        checks = []
        for clock in analysis.CLOCKS:
            r = result[clock]["controls"][key]
            check = "Pass" if analysis.stable([r]) else "Fail"
            checks.append(f"{r[0]:.4f} | {limits(r, 4)} | {check}")
        rows.append(f"| {label(key)} | " + " | ".join(checks) + " |")
    return rows


def details(result, docs):
    rows = [
        "## What the measurements include",
        "",
        "All times below are in **seconds**. Total includes checking the full arrays",
        "and state. Work runs from opening the local input to closing the output,",
        "minus those checks. Peak process memory includes imports and checks and",
        "is the maximum across eight processes. Startup and downloads are excluded",
        "from both clocks. [All 64 visits](visits.csv) retain order and nanoseconds.",
        "",
        "| Method | Pass | CPU total | Checks | Work | Elapsed total | Checks | Work | Peak MiB |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in study.POLICIES:
        for arm in (key, key + "_repeat"):
            values = [
                result[clock]["sums"][arm][part] / analysis.SECOND
                for clock in analysis.CLOCKS
                for part in ("total", "audit", "work")
            ]
            vals = " | ".join(f"{v:.3f}" for v in values)
            which = "Primary" if key == arm else "Repeat"
            rows.append(f"| {label(arm)} | {which} | {vals} | {result['rss'][arm] / 1024:.1f} |")
    rows += [
        "",
        "### Which jobs ran?",
        "",
        "Each runner checks its input and output files, wheel, loaded native library",
        "and reference stack. Seven groups have one star passing the screen. The",
        "last still reads, checks and writes all eight rows. Numbers index the",
        "original Gaia sample, starting at zero.",
        "",
        "| Group | Source indices | CPU | Logical CPU | Raw record |",
        "|---:|---|---|---:|---|",
    ]
    for b in result["batches"]:
        i = b["index"]
        url = f"{PROJECT}/actions/runs/{verify.RUN}/job/{b['job']}"
        targets = ", ".join(map(str, b["indices"]))
        rows.append(
            f"| [{i}]({url}) | {targets} | {b['model']} | {b['cpu']} | "
            f"[budget{i:02d}.json](budget{i:02d}.json) |"
        )
    build = docs[0]["binaries"]
    rows.extend(
        [
            "",
            f"Wheel SHA-256 `{build['wheel']}`",
            "",
            f"Native library SHA-256 `{build['native']}`",
        ]
    )
    return rows


def render(result, docs):
    intro = [
        "# Eclipse searches from CSV to CSV",
        "",
        "[Overview](README.md) · [Measurement plan](METHOD.md) · [Visit clocks](visits.csv)"
        " · [Verification](verify.py)",
        "",
        "Astropy 7.2.4 and the [Rastropy build]"
        f"({PROJECT}/tree/{verify.REVISION}) processed the same",
        "23,462 ZTF measurements. Each pass read all 64 stars. Only the initial",
        "selection changed which reached the two period searches. Each job used",
        "one logical CPU. The [injection experiment](../eclipse_selection/README.md)",
        "asks how the selection changes the recovery of added signals.",
    ]
    groups = [intro, budget(result), same_work(result), details(result, docs)]
    return "\n\n".join("\n".join(g) for g in groups) + "\n"
