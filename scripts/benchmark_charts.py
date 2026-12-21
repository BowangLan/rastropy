"""Rebuild the guide comparisons from the archived paired wall clocks."""

import argparse
import json
import os
import re
from math import log10
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "docs/benchmarks"
GUIDES = ROOT / "docs/guide"

# Keep the four observing programs in the same order in both figures.
METHODS = [
    ("WCS(header)", "TESS · TAN-SIP image header", 304, "tess"),
    ("series.loc[keys]", "Kepler · 2,088 indexed times", 303, "large"),
    ("Time(…).to_value(…)", "NANOGrav · 829,357 dates", 305, "full"),
    ("jackknife_stats(x, np.mean)", "SDSS · 7,441 redshift residuals", 359, "mean"),
    ("TimeSeries(time=t)", "1,048,576 ordered times", 303, "million"),
    ("TimeSeries(time=t)", "1,048,576 shuffled times", 303, "shuffled"),
]
# The trace comes from the warm-up visit, excluded from the timing summary.
# An empty trace is expected when the shuffled dates need Astropy's sort.
METHOD_SCOPES = {
    (304, "tess"): ("accelerate_wcs_headers", {"wcs.init|rust|SIP": 20}),
    (303, "large"): ("accelerate_index_lookup", {"table.time_lookup|rust|points": 1}),
    (305, "full"): (
        "accelerate_time_scales",
        {"time.input|rust|mjd.text": 1, "time.output|rust|jd.text": 1},
    ),
    (359, "mean"): ("accelerate_jackknife", {"stats.jackknife_stats|rust|mean": 1}),
    (303, "million"): ("accelerate_time_order", {"time.argsort|rust|already ordered": 3}),
    (303, "shuffled"): ("accelerate_time_order", {}),
}
# Captions describe only the work recorded in the verified dispatch traces above.
METHOD_WORK = {
    (304, "tess"): "Rust prepares FITS cards and SIP coefficients",
    (303, "large"): "Rust looks up all 2,088 times in one call",
    (305, "full"): "Rust parses MJD text and formats JD text",
    (359, "mean"): "Rust computes the leave-one-out means",
    (303, "million"): "Rust checks order so Astropy can skip sorting",
    (303, "shuffled"): "Astropy sorts the shuffled times",
}
FILE_SCOPES = {
    (304, "export"): METHOD_SCOPES[304, "tess"],
    (303, "export"): METHOD_SCOPES[303, "large"],
    (305, "file"): METHOD_SCOPES[305, "full"],
    (359, "survey"): (
        "accelerate_jackknife",
        {f"stats.jackknife_stats|rust|{stat}": 199 for stat in ("mean", "median", "std")},
    ),
}
FILES = [
    ("TESS sky footprints", "10 FITS images → 80 sky corners", 304, "export"),
    ("Kepler event selection", "17 FITS files → 2,088 events", 303, "export"),
    ("NANOGrav timestamps", "829,357 dates · MJD → JD", 305, "file"),
    ("SDSS jackknife estimates", "283,225 spectra → 199 bins", 359, "survey"),
]
SDSS_FILES = [
    ("7,441 spectra", "1 redshift bin", 359, "survey", "medium"),
    ("55,027 spectra", "8 redshift bins", 359, "survey", "large"),
    ("283,225 spectra", "199 redshift bins", 359, "survey", "super"),
]
SDSS_STATS = [
    ("Mean", "np.mean", 359, "mean", "super"),
    ("Median", "np.median", 359, "median", "super"),
    ("Standard deviation", "np.std", 359, "std", "super"),
]


def measurements(study, case, tier="super", *, scopes=None):
    folder = STUDIES / f"development{study}"
    if study == 359:
        # This campaign kept the warm-up separately and batched each arm independently.
        record = json.loads((folder / f"{tier}.json").read_bytes())
        warmup = {k: v[case] for k, v in record["warmup"].items()}
        observed = "output"
        samples = [{k: v[case] for k, v in row["arms"].items()} for row in record["samples"]]
        if record["tier"] != tier or len(samples) != 12:
            raise ValueError(f"Incomplete SDSS sample for {tier}")

        def elapsed(row):
            return row["wall"] / row["count"]

        seed = 2842026  # development359/analysis.py
    else:
        record = json.loads((folder / f"{case}.json").read_bytes())
        rounds = record["rounds"]
        if not record["complete"] or [r["index"] for r in rounds] != list(range(13)):
            raise ValueError(f"Incomplete study {study}/{case}")
        samples = [r["samples"] for r in rounds[1:]]  # Round zero traced dispatch.
        warmup = rounds[0]["samples"]
        observed = "observed"
        batch = len(record["prepared"]) if case == "tess" else record.get("builds", 1)

        def elapsed(row):
            return row["wall"] / batch

        seed = study * 10000 + 2026

    if scopes is not None:
        scope, calls = scopes[study, case]
        verify_method(warmup, samples, observed, calls)

    def times(arm):
        return np.array([elapsed(row[arm]) for row in samples])

    stock, scoped, repeat = map(times, ("stock", "current", "control"))
    result = summarize(stock, scoped, repeat, seed)
    if study == 359:
        result["previous"] = median(times("prior")) / 1e6
    if not result["stable"]:
        raise ValueError(f"Unstable stock control for {study}/{case}")
    if scopes is not None:
        result["scope"] = scope
        if not calls:
            result["note"] = "Astropy sort"
    return result


def verify_method(warmup, samples, observed, calls):
    arms = ("stock", "control", "current")
    reference = warmup["stock"][observed]
    for i, visit in enumerate([warmup, *samples]):
        for arm in arms:
            row = visit[arm]
            expected = calls if i == 0 and arm == "current" else {}
            if row["calls"] != expected:
                raise ValueError(f"Unexpected {arm} dispatch in visit {i}")
            if row[observed] != reference or (observed == "observed" and not row["restored"]):
                raise ValueError(f"Changed {arm} observation or binding in visit {i}")


def summarize(stock, scoped, repeat, seed):
    """Summarize paired nanosecond clocks, retaining uncertainty in the stock repeat."""
    n = len(stock)
    indices = np.random.default_rng(seed).integers(n, size=(10_000, n))

    def interval(ratios):
        return np.percentile(np.median(ratios[indices], axis=1), [2.5, 97.5])

    left, right = interval(stock / repeat)
    ratios = stock / scoped
    low, high = interval(ratios)
    return dict(
        stock=median(stock) / 1e6,
        scoped=median(scoped) / 1e6,
        ratio=median(ratios),
        low=low,
        high=high,
        stable=bool(0.95 <= left <= right <= 1.05),
        repeat_interval=[left, right],
    )


def chart(
    title,
    rows,
    mobile,
    *,
    seconds_at_ms=10000,
    stock_label="Astropy",
    scoped_label="Rastropy",
    show_saved=False,
    previous_label=None,
    baseline_label=None,
    microseconds=False,
):
    width, step, margin = (360, 112, 13) if mobile else (900, 78, 22)
    methods = all("scope" in row for _, _, row in rows)
    if methods:
        step = 133 if mobile else 95
    captions = methods and all("work" in row for _, _, row in rows)
    if mobile and captions:
        step += 21
    arms = [("stock", stock_label), ("scoped", scoped_label)]
    if previous_label:
        arms.insert(1, ("previous", previous_label))
        step += 25
    if baseline_label:
        arms.insert(-1, ("baseline", baseline_label))
        step += 25
    height = 53 + step * len(rows)
    edge = width - margin
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Arial, sans-serif" role="img">',
        f"<title>{title} · median elapsed time</title>",
        "<desc>Compare bars within each row. Shorter is faster. "
        "Speedups are medians of paired ratios.</desc>",
        """<style>
text{fill:#172337;font-variant-numeric:tabular-nums}
.bg{fill:#f6f8fb}.rule{stroke:#d7dee8}.sub{fill:#485972}
.stock{fill:#465e80}.scoped{fill:#c41747}
@media(prefers-color-scheme:dark){
text{fill:#eff4fa}.bg{fill:#161e2b}.rule{stroke:#334155}.sub{fill:#b5c3d7}
.stock{fill:#9db5d6}.scoped{fill:#ff7697}}
</style>""",
        '<rect width="100%" height="100%" rx="12" class="bg"/>',
    ]

    if previous_label:
        svg.append(
            "<style>.previous{fill:#08756b}"
            "@media(prefers-color-scheme:dark){.previous{fill:#78d3c6}}</style>"
        )

    if baseline_label:
        svg.append(
            "<style>.baseline{fill:#78559d}"
            "@media(prefers-color-scheme:dark){.baseline{fill:#c5a9ed}}</style>"
        )

    def label(x, y, text, size, style="", bold=False, end=False):
        weight = "bold" if bold else "normal"
        anchor = "end" if end else "start"
        svg.append(
            f'<text x="{x}" y="{y}" class="{style}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(text)}</text>'
        )

    label(margin, 30, title, 16 if mobile else 19, bold=True)
    if not mobile:
        label(324, 30, "Median time · shorter is faster", 16, "sub")
    label(edge, 30, "Speedup", 15 if mobile else 16, "sub", end=True)
    for i, (name, detail, m) in enumerate(rows):
        svg.append(f'<g transform="translate(0 {45 + i * step})">')
        svg.append(f'<path d="M{margin} 0H{edge}" class="rule"/>')
        if methods:
            label(margin, 23 if mobile else 27, name, 15 if mobile else 18, bold=True)
            label(
                margin,
                44 if mobile else 51,
                m.get("scope_label", m["scope"] + "()"),
                14 if mobile else 16,
                "scoped",
            )
            label(margin, 65 if mobile else 74, detail, 14 if mobile else 16, "sub")
        else:
            label(margin, 24 if mobile else 34, name, 15 if mobile else 19, bold=True)
            label(margin, 44 if mobile else 57, detail, 14 if mobile else 16, "sub")
        if captions:
            label(
                margin if mobile else 324,
                86 if mobile else 24,
                m["work"],
                14 if mobile else 15,
                "sub",
            )
        note = m.get("note")
        if note is None:
            note = "No clear gain" if m["low"] <= 1 <= m["high"] else ""
        if show_saved and not note and m["ratio"] and m["ratio"] > 1:
            saved = 100 * (1 - 1 / m["ratio"])
            note = ">99.9% saved" if saved >= 99.95 else f"{saved:.1f}% saved"
        speed_y = 52 if methods else 45
        if show_saved and not methods and not previous_label:
            speed_y = 38  # Leave room for the saved time on two-bar rows.
        label(
            edge,
            26 if mobile else speed_y,
            f"{m['ratio']:.2f}×" if m["ratio"] is not None else "—",
            18 if mobile else 23,
            "sub" if note and not note.endswith("% saved") else "",
            bold=True,
            end=True,
        )
        if note:
            label(
                edge,
                45
                if mobile
                else (77 if captions or (previous_label and show_saved) else 72 if methods else 64),
                note,
                13 if mobile else 15,
                "sub",
                end=True,
            )
        longest = max(m[k] for k, _ in arms)
        for j, (key, backend) in enumerate(arms):
            y = (56 if mobile else 20) + j * 25
            if methods:
                y += 21 if mobile else 8
            if captions:
                y += 21 if mobile else 9
            label(margin if mobile else 324, y + 12, backend, 14 if mobile else 17, key)
            bar = (148 if mobile else 220) * m[key] / longest
            start = 86 if mobile else 416
            svg.append(f'<rect x="{start}" y="{y}" width="{bar:.3f}" height="13" class="{key}"/>')
            # Keep the linear scale even for subpixel bars. Mark their true endpoints.
            if 0 < bar < 2:
                svg.append(f'<circle cx="{start + bar:.3f}" cy="{y + 6.5}" r="3.5" class="{key}"/>')
            # Use the same unit on both sides, including sub-millisecond calls.
            if microseconds and longest < 1:
                time = f"{m[key] * 1000:.2f} µs"
            else:
                time = f"{m[key] / 1000:.3f} s" if longest >= seconds_at_ms else f"{m[key]:,.3f} ms"
            label(edge if mobile else 763, y + 12, time, 14 if mobile else 17, end=True)
        svg.append("</g>")
    return "\n".join([*svg, "</svg>", ""])


def surveys():
    """Pair two separate studies of each call by source and dispatch scope."""
    for method, job in zip(METHODS[:4], FILES, strict=True):
        name, detail, study, case = method
        m = measurements(study, case, scopes=METHOD_SCOPES)
        label, sample, report, key = job
        full = measurements(report, key, scopes=FILE_SCOPES)
        if study != report or m["scope"] != full["scope"] or not m["stable"] or not full["stable"]:
            raise ValueError(f"Review {name} and {label} before pairing results")
        program, _, task = label.partition(" ")
        yield (
            program,
            case,
            key,
            dict(label=name, input=detail, **m),
            dict(label=task, input=sample, **full),
        )


def overview(pairs, mobile):
    """Show ratios on a common decade axis. Each job has its own stock baseline."""
    width, left, span, step = (360, 72, 219, 116) if mobile else (900, 393, 417, 92)
    start = 70 if mobile else 54
    height = start + len(pairs) * step + 8
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Arial, sans-serif" role="img">',
        "<title>Rastropy speedup over Astropy by survey</title>",
        "<desc>Each step to the right is ten times faster. Circles mark the call alone. "
        "Squares mark a related job including reading and writing files.</desc>",
        """<style>
text{fill:#172337;font-variant-numeric:tabular-nums}
.bg{fill:#f6f8fb}.rule{stroke:#d7dee8}.sub{fill:#485972}
.call{fill:#bb1745}.job{fill:#006f68}
@media(prefers-color-scheme:dark){
text{fill:#eff4fa}.bg{fill:#161e2b}.rule{stroke:#334155}.sub{fill:#b5c3d7}
.call{fill:#ff809d}.job{fill:#75dbcb}}
</style>""",
        '<rect width="100%" height="100%" rx="12" class="bg"/>',
    ]

    def label(x, y, text, size, style="", weight="normal", anchor="start"):
        svg.append(
            f'<text x="{x}" y="{y}" class="{style}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(text)}</text>'
        )

    margin = 12 if mobile else 22
    label(margin, 28, "Rastropy speedup over Astropy", 17 if mobile else 19, weight="bold")
    for i, tick in enumerate(("1×", "10×", "100×", "1,000×")):
        x = left + i * span // 3
        label(x, start - 14 if mobile else 28, tick, 14 if mobile else 16, "sub", anchor="middle")
    for i, (program, _, _, method, job) in enumerate(pairs):
        svg.append(f'<g transform="translate(0 {start + i * step})">')
        svg.append(f'<path d="M{margin} 0H{width - margin}" class="rule"/>')
        label(
            margin,
            22 if mobile else 26,
            program + " · " + job["label"],
            16 if mobile else 18,
            weight="bold",
        )
        label(margin, 43 if mobile else 49, method["label"], 14 if mobile else 16, "sub")
        if not mobile:
            label(margin, 72, method["scope"] + "()", 16, "call")
        top = 68 if mobile else 31
        for j in range(4):
            x = left + j * span // 3
            svg.append(f'<path d="M{x} {top - 11}v51" class="rule"/>')
        for j, (name, style, row) in enumerate(
            [("Call", "call", method), ("File job", "job", job)]
        ):
            ratio = row["ratio"]
            if not 1 <= ratio <= 1000:
                raise ValueError("Speedup outside the overview axis")
            y = top + j * 28
            x = left + span * log10(ratio) / 3
            label(margin if mobile else 315, y + 5, name, 14 if mobile else 16, style, "bold")
            svg.append(
                f'<rect x="{left}" y="{y - 2}" width="{x - left:.2f}" height="4" class="{style}"/>'
            )
            if j == 0:
                svg.append(f'<circle cx="{x:.2f}" cy="{y}" r="6" class="call"/>')
            else:
                svg.append(
                    f'<rect x="{x - 5:.2f}" y="{y - 5}" width="10" height="10" class="job"/>'
                )
            label(round(x) + 12, y + 5, f"{ratio:.2f}×", 15 if mobile else 18, style, "bold")
        svg.append("</g>")
    return "\n".join([*svg, "</svg>", ""])


def figure_source(page, asset):
    """Read the actual page and derive the relative URL it should use."""
    return page.read_text(), Path(os.path.relpath(asset, page.parent)).as_posix()


def check_description(name, rows):
    chapter = "catalogs" if name.startswith("sdss-") else "calls"
    readme, stem = figure_source(GUIDES / f"{chapter}.md", ROOT / "assets" / name)
    if f'srcset="{stem}-mobile.svg"' not in readme:
        raise ValueError(f"Missing mobile figure for {name}")
    alt = re.search(rf'src="{re.escape(stem)}\.svg" alt="([^"]+)"', readme)
    if not alt or re.findall(r"[\d.]+×", alt[1]) != [f"{m['ratio']:.2f}×" for _, _, m in rows]:
        raise ValueError(f"Check the guide alternative text for {name}")
    for _, _, m in rows:
        if "scope" in m and m["scope"] not in alt[1]:
            raise ValueError(f"Missing {m['scope']} in the alternative text for {name}")


def check_docs(figures):
    guide = (ROOT / "docs/benchmarks.md").read_text()
    section = guide.split("## Astropy methods and Rastropy scopes\n", 1)[1].split("\n## ", 1)[0]
    cells = [line.split(") | ", 1)[1] for line in section.splitlines() if line.startswith("| [")]
    expected = []
    for name, rows in figures.items():
        check_description(name, rows)
        if name.startswith("sdss-"):
            continue
        for _, _, m in rows:
            expected.append(
                f"{m['stock']:,.3f} | {m['scoped']:,.3f} | "
                f"{m['ratio']:.3f}× [{m['low']:.3f}, {m['high']:.3f}] |"
            )
    if cells != expected:
        raise ValueError("Benchmark guide tables differ from the paired measurements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on stale figures")
    args = parser.parse_args()
    pairs = list(surveys())
    if args.check:
        check_description(
            "survey-speedups",
            [("", "", m) for *_, method, job in pairs for m in (method, job)],
        )
    for mobile in (False, True):
        path = ROOT / "assets" / ("survey-speedups" + ("-mobile" if mobile else "") + ".svg")
        content = overview(pairs, mobile).encode()
        if args.check:
            if path.read_bytes() != content:
                raise SystemExit(
                    f"Stale {path.name}. Run uv run python scripts/benchmark_charts.py"
                )
        else:
            path.write_bytes(content)
    figures = {}
    for name, title, cases, scopes in [
        ("method-timings", "Astropy vs. Rastropy", METHODS, METHOD_SCOPES),
        ("file-timings", "File to file · Rastropy scope", FILES, FILE_SCOPES),
        ("sdss-files", "SDSS · FITS to ECSV", SDSS_FILES, None),
        ("sdss-stats", "SDSS · 7,441 residuals", SDSS_STATS, None),
    ]:
        rows = [(label, detail, measurements(*key, scopes=scopes)) for label, detail, *key in cases]
        if name == "method-timings":
            for (*_, study, case), (_, _, row) in zip(cases, rows, strict=True):
                row["work"] = METHOD_WORK[study, case]
        figures[name] = rows
        for mobile in (False, True):
            path = ROOT / "assets" / (name + ("-mobile" if mobile else "") + ".svg")
            content = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=0 if name == "sdss-files" else 10000,
                previous_label="Prior" if name.startswith("sdss-") else None,
                show_saved=True,
            ).encode()
            if args.check:
                if path.read_bytes() != content:
                    raise SystemExit(
                        f"Stale {path.name}. Run uv run python scripts/benchmark_charts.py"
                    )
            else:
                path.write_bytes(content)
    if args.check:
        check_docs(figures)


if __name__ == "__main__":
    main()
