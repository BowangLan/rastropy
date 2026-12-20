"""Report the registered endpoint, every secondary comparison and detection counts."""

from docs.benchmarks.sparse_dispatch.study import BASELINE, PAIRS
from docs.benchmarks.sparse_dispatch.verify import (
    HASHES,
    JOBS,
    PROJECT,
    REVISION,
    RUN,
    SEED,
    SOURCE,
    earlier,
)
from docs.benchmarks.variability.study import CLOCKS
from examples.sparse_survey import AMPLITUDES

NAMES = dict(stock="Astropy", earlier="Earlier Rastropy", rust="Rastropy")
LABELS = dict(
    wall="Screening, wall", cpu="Screening, CPU", fit_wall="Fit, wall", fit_cpu="Fit, CPU"
)
SHAPES = ("One bright visit", "Three bright visits", "Two faint visits")


def interval(x, digits=2):
    center, lo, hi = x
    return f"{center:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def result(p):
    note = p["decision"] + (" · ≥100×" if p["hundred"] else "")
    if note != "Withheld":
        return f"{note} · {interval(p['ratio'])}"
    return note


def control(p, key):
    x = p["checks"][key]
    value = interval(x, 4)
    return f"**{value}**" if x[1] < 0.95 or x[2] > 1.05 else value


def rate(hit, n):
    p, lower, upper = earlier.wilson(hit, n)
    return f"{hit:,} · {p:.3%} [{lower:.3%}, {upper:.3%}]"


def report(data):
    url = f"{PROJECT}/actions/runs/{RUN}"
    lines = [
        "# Screening the same simulated sources with three implementations",
        "",
        "This report compares the original Astropy call with Rastropy before and after changing "
        "the Python checks that select the Rust path. Both Rastropy versions use identical Rust "
        "extension bytes within a run. All three methods agree on every boundary, flag and hit.",
        "",
        f"[Registered protocol](METHOD.md) · [Source]({PROJECT}/tree/{REVISION}) · "
        f"[Earlier dispatcher]({PROJECT}/tree/{BASELINE}) · [Six-process run]({url}) · "
        "[Interactive comparison](compare.html)",
        "",
        "## Screening on one CPU",
        "",
        "Times are totals in seconds from the first process for each method. They include "
        "fitting and detection on prepared arrays. The factors are medians of within-draw "
        "ratios, followed by 95% bootstrap intervals. The two-million row in the Astropy / "
        "Rastropy column is the primary endpoint. All other comparisons are exploratory.",
        "",
        "| Simulated sources | Astropy (s) | Earlier (s) | Rastropy (s) | Astropy / Rastropy | "
        "Earlier / Rastropy |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for entry in data.values():
        r = entry["groups"]["all"]
        ts = " | ".join(f"{r['seconds'][k]['wall']:,.6f}" for k in NAMES)
        ratios = " | ".join(result(r["pairs"][k]["wall"]) for k in ("current", "change"))
        lines.append(f"| {r['size']:,} | {ts} | {ratios} |")
    lines.extend(
        [
            "",
            "For each clock, both repeat intervals must lie inside 0.95–1.05. A failing control "
            "appears in bold. Withheld comparisons keep the measurements and omit the factor. "
            "Faster requires a median above 1.05 and a lower bound above 1. Slower requires "
            "a median below 0.95 and an upper bound below 1. The ≥100× designation requires a "
            "lower bound of at least 100. No adjustment for multiple comparisons.",
            "",
            f"The bootstrap resamples whole matched draws 10,000 times with seed {SEED}. "
            "The fixed warm-up never enters these tables. Different tiers ran on different "
            "hosts and reused seeds. Do not pool them into a larger sample.",
            "",
            "Peak resident memory covers the entire measured process, including validation. "
            "The fit clock is nested in the screening clock. Neither clock covers simulation "
            "or loading the observation template.",
            "",
            "## Recovery and false alarms",
            "",
            "These counts are identical to those in the "
            "[original simulation](../variability/REPORT.md). "
            "The table covers two million sources. A split means more than one interval. A flag "
            "requires an excursion of four formal errors. "
            "A hit also requires the correct direction "
            "and intersection over union of at least one half in visit indices. Amplitude is in "
            "units of the median visit error. Intervals on proportions are 95% Wilson intervals.",
            "",
            "| Signal | Amplitude | Sources | Splits | "
            "Flags and 95% interval | Hits and 95% interval |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    d = data["super"]["groups"]["all"]["counts"]
    for i, n in enumerate(d["n"]):
        name = SHAPES[(i - 1) // 5] if i else "Noise only"
        strength = AMPLITUDES[(i - 1) % 5] if i else 0
        hits = rate(d["hit"][i], n) if i else "—"
        lines.append(
            f"| {name} | {strength} | {n:,} | {d['split'][i]:,} | "
            f"{rate(d['flag'][i], n)} | {hits} |"
        )
    lines.extend(
        [
            "",
            "## Measurements by length and clock",
            "",
            f"Astropy 7.2.4, NumPy 2.5.5, CPython 3.12.16, Linux x86-64. Source inventory of "
            f"{SOURCE['files']} files with combined SHA-256 `{SOURCE['combined']}`.",
            "",
            "Each repeat column gives time divided by the time of the same implementation in a "
            "different process on the same inputs. All times below are in seconds. For a fixed "
            "number of visits the total covers one fifth of the tier.",
            "",
        ]
    )
    for tier, entry in data.items():
        main = entry["groups"]["all"]
        peak = ", ".join(f"{NAMES[k]} {main['mib'][k]:.1f}" for k in NAMES)
        lines.extend(
            [
                f"### {main['size']:,} sources · {main['draws']} draws",
                "",
                f"{entry['host']}. Peak RSS in MiB for {peak}.",
                f"[Raw times, counts and hashes]({tier}.json) · "
                f"[Job]({url}/job/{JOBS[tier]}) · SHA-256 `{HASHES[tier]}`",
                "",
            ]
        )
        for comp, (a, _, b, _) in PAIRS.items():
            lines.extend(
                [
                    f"#### {NAMES[a]} / {NAMES[b]}",
                    "",
                    f"| Visits | Stage | {NAMES[a]} | {NAMES[b]} | Factor and 95% interval | "
                    f"{NAMES[a]} repeat | {NAMES[b]} repeat |",
                    "|---|---|---:|---:|---:|---:|---:|",
                ]
            )
            for n, g in entry["groups"].items():
                t = g["seconds"]
                for c in CLOCKS:
                    p = g["pairs"][comp][c]
                    lines.append(
                        f"| {n} | {LABELS[c]} | {t[a][c]:.6f} | {t[b][c]:.6f} | "
                        f"{result(p)} | {control(p, a)} | {control(p, b)} |"
                    )
            lines.append("")
    return "\n".join(lines)
