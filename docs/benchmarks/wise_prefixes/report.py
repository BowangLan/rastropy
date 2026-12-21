"""Summarize the two engineering choices, including controls and uncertain estimates."""

from docs.benchmarks.figures import Figure
from docs.benchmarks.wise_history.report import CLOCKS, STAGES, span
from docs.benchmarks.wise_prefixes import study, verify

LABEL = {
    "astropy": "Astropy · individual",
    "direct": "Rastropy · individual",
    "astropy_batch": "Astropy · batched",
    "direct_batch": "Rastropy · batched",
}
QUESTIONS = {
    "batch_solver": "Switch imports with batched review",
    "individual_solver": "Switch imports with individual review",
    "astropy_review": "Batch the review with Astropy",
    "direct_review": "Batch the review with Rastropy",
    "combined": "Change the import and batch the review",
}


def seconds(report, stage, clock):
    entries = report["comparisons"]
    return {
        k: entries[group][stage][clock]["median"][k]
        for group in ("individual_solver", "batch_solver")
        for k in verify.PAIRS[group]
    }


def status(item):
    if item["decision"] == "Withheld":
        return "Withheld"
    return f"{item['ratio'][0]:.2f}×"


def graphic(report, mobile=False):
    totals = seconds(report, "total", "cpu")
    c = report["comparisons"]
    title = "Time for 8,989 WISE decisions"
    desc = ". ".join(f"{LABEL[k]} took {s:.3f} CPU seconds" for k, s in totals.items())
    width, height, margin = (412, 628, 18) if mobile else (960, 514, 32)
    end = width - margin
    f = Figure(width, height, title, desc + ". The four programs returned identical results.")
    f.text(margin, 38 if mobile else 47, title, 20 if mobile else 31, 720)
    if mobile:
        f.text(margin, 69, "17,978 Bayesian Blocks fits", 16, 530, "muted")
        f.text(margin, 94, "Median CPU seconds  ·  Shorter is faster", 15, 520, "muted")
    else:
        f.text(
            margin,
            81,
            "17,978 Bayesian Blocks fits  ·  Median CPU seconds  ·  Shorter is faster",
            18,
            510,
            "muted",
        )
    start = margin if mobile else 165
    finish = end if mobile else end - 122
    for i, (k, name) in enumerate(
        (
            ("individual_solver", "Review one at a time"),
            ("batch_solver", "Review in batches"),
        )
    ):
        row = (137 if mobile else 130) + (194 if mobile else 152) * i
        f.text(margin, row, name, 17 if mobile else 21, 690)
        result = c[k]["total"]["cpu"]
        f.text(end, row, status(result), 17 if mobile else 21, 690, "ink", "end")
        for j, key in enumerate(verify.PAIRS[k]):
            value = totals[key]
            label, color = ("Rastropy", "rust") if j else ("Astropy", "stock")
            y = row + (37 if mobile else 43) + j * (58 if mobile else 44)
            f.text(margin, y, label, 16 if mobile else 18, 610, color)
            f.text(end, y, f"{value:.3f} s", 16 if mobile else 18, 610, "ink", "end")
            top = y + 11 if mobile else y - 15
            h = 13 if mobile else 20
            f.bar(start, top, finish - start, h, "track", 3)
            f.bar(start, top, (finish - start) * value / max(totals.values()), h, color, 2)
        f.line(margin, row + (156 if mobile else 118), end, row + (156 if mobile else 118))
    y = 516 if mobile else 437
    f.text(margin, y, "Same alerts in all four files", 17 if mobile else 20, 690)
    for i, label in enumerate(
        (
            "Each ratio changes only the fitting library.",
            "Times include fitting, review and writing."
            if mobile
            else "Times include data checks, fits, decisions and writing the CSV.",
        )
    ):
        f.text(margin, y + (i + 1) * 29, label, 15 if mobile else 17, 510, "muted")
    return f.svg()


def render(report):
    h, results = report["head"], report["comparisons"]
    answers = report["checks"]["astropy"]["result"]
    lines = [
        "# WISE review times with Astropy and Rastropy",
        "",
        "[Study plan](METHOD.md) · [Programs and results](README.md) · "
        "[Every round](timings.csv) · [All estimates](costs.json)",
        "",
        f"The four programs wrote the same {answers['updates']:,} decisions, "
        f"including {answers['alerts']:,} alerts on {answers['sources']:,} sources. "
        f"The fits contained {answers['boundaries']:,} boundaries. The untimed runs "
        "checked their values, baselines, masks and exact prefix arguments. Both "
        "Rastropy traces showed 17,978 native fits. All timed processes reproduced "
        "the reference hashes without tracing.",
        "",
        "## How to read the comparisons",
        "",
        "All times are in seconds. Each speed ratio divides the first program’s "
        "time by the second program’s time within a round. Differences subtract "
        "the second from the first. Each estimate is the median of 16 pairs. "
        "Ranges use 10,000 whole-round resamples with replacement. Dividing the "
        "two displayed medians can give a different answer.",
        "",
        "The primary comparison changes only the fitting library in the batched "
        "program and measures the whole replay in CPU seconds. Classify covers "
        "review of the earlier measurements and decisions on new ones. Each "
        "program starts with prepared visits and includes validation, fitting, "
        "classification and output through file close. Imports, file setup, "
        "loading observations, post-run verification and tracing are outside "
        "the timed interval.",
        "",
        "An estimate marked Withheld failed a repeat check. Inconclusive means "
        "the controls passed and the difference did not meet the declared threshold. "
        "The intervals describe this one machine. They cannot measure variation "
        "over new computers, populations or alert policies.",
        "",
    ]
    for name, (a, b) in verify.PAIRS.items():
        lines.extend(
            [
                "## " + QUESTIONS[name],
                "",
                f"First program **{LABEL[a]}**. Second program **{LABEL[b]}**.",
                "",
                "| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |",
                "|---|---|---:|---:|---:|---:|---|",
            ]
        )
        for clock, unit in CLOCKS.items():
            for stage, title in STAGES.items():
                item = results[name][stage][clock]
                m = item["median"]
                r = span(item["ratio"]) if item["ratio"] else "—"
                lines.append(
                    f"| {unit} | {title} | {m[a]:.5f} | {m[b]:.5f} | {r} | "
                    f"{span(item['saving'], 5)} | {item['decision']} |"
                )
        lines.append("")
    lines.extend(
        [
            "## Repeat checks",
            "",
            "Each independent repeat runs the same program in another process. "
            "The ratio of original to repeat time must have both endpoints inside "
            "[0.95, 1.05] for **both** programs in a comparison. The decision uses "
            "unrounded endpoints.",
            "",
            "| Program | Clock | Stage | Original / repeat | Within bounds |",
            "|---|---|---|---:|---|",
        ]
    )
    for key in study.PRIMARY:
        group = "batch_solver" if key.endswith("_batch") else "individual_solver"
        for clock, unit in CLOCKS.items():
            for stage, title in STAGES.items():
                control = results[group][stage][clock]["checks"][key]
                ok = "Yes" if control[1] >= 0.95 and control[2] <= 1.05 else "No"
                lines.append(f"| {LABEL[key]} | {unit} | {title} | {span(control, 4)} | {ok} |")
    lines.extend(
        [
            "",
            "## Process memory",
            "",
            "Peak resident memory includes the interpreter, visit data and imports. "
            "All 16 rounds contribute. Each median describes the process peaks.",
            "",
            "| Program | Median MiB | Maximum MiB |",
            "|---|---:|---:|",
        ]
    )
    for key, m in report["rss"].items():
        lines.append(f"| `{key}` | {m['median']:.2f} | {m['peak']:.2f} |")
    lines.extend(
        [
            "",
            "## Reproducibility",
            "",
            f"The [recorded job](https://github.com/BowangLan/rastropy/actions/runs/{verify.RUN}) "
            f"ran on one logical CPU of a {h['host']['model']} at "
            f"[`{verify.REVISION[:7]}`]"
            f"(https://github.com/BowangLan/rastropy/tree/{verify.REVISION}). "
            "It used CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and the "
            "[public Linux wheel](../../releases/preview-20261221-c4cadf2/builds.json). "
            "The [setup failure](ATTEMPTS.md) occurred before any worker started.",
            "",
            "[Artifact hashes](record.json) · [Process journal](journal.jsonl) · "
            "[Earlier-visit fits](../wise_history/evidence/edges.json.xz) · "
            "[Decisions](../wise_history/evidence/astropy.csv)",
            "",
            "Both reference files exactly match the original experiment. Only these "
            "identical answer files are shared. All 140 processes were new. The four "
            "untimed checks and eight warm-ups are excluded from the 128 scored "
            "measurements. The journal includes all of them.",
            "",
        ]
    )
    return "\n".join(lines)
