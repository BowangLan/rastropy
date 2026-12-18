"""Rebuild the README comparisons from the archived paired wall clocks."""

import argparse
import json
import re
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "docs/benchmarks"

# Keep the four observing programs in the same order in both figures.
METHODS = [
    ("WCS(header)", "TESS · TAN-SIP image header", 304, "tess"),
    ("series.loc[keys]", "Kepler · 2,088 indexed times", 303, "large"),
    ("Time(…).to_value(…)", "NANOGrav · 829,357 dates", 305, "full"),
    ("jackknife_stats(x, np.mean)", "SDSS · 7,441 redshift residuals", 309, "mean"),
    ("TimeSeries(time=t)", "1,048,576 ordered times", 303, "million"),
    ("TimeSeries(time=t)", "1,048,576 shuffled times", 303, "shuffled"),
]
FILES = [
    ("TESS sky footprints", "10 FITS images → 80 sky corners", 304, "export"),
    ("Kepler event selection", "17 FITS files → 2,088 events", 303, "export"),
    ("NANOGrav timestamps", "829,357 dates · MJD → JD", 305, "file"),
    ("SDSS jackknife estimates", "283,225 spectra → 199 bins", 309, "survey"),
]
SDSS_FILES = [
    ("7,441 spectra", "1 redshift bin", 309, "survey", "medium"),
    ("55,027 spectra", "8 redshift bins", 309, "survey", "large"),
    ("283,225 spectra", "199 redshift bins", 309, "survey", "super"),
]
SDSS_STATS = [
    ("Mean", "np.mean", 309, "mean", "super"),
    ("Median", "np.median", 309, "median", "super"),
    ("Standard deviation", "np.std", 309, "std", "super"),
]


def measurements(study, case, tier="super"):
    folder = STUDIES / f"development{study}"
    if study == 309:
        # This campaign kept the warm-up separately and batched each arm independently.
        record = json.loads((folder / f"{tier}.json").read_bytes())[tier]
        samples = [row["arms"] for row in record["samples"]]
        if record["tier"] != tier or len(samples) != {"medium": 16, "large": 12, "super": 8}[tier]:
            raise ValueError(f"Incomplete SDSS sample for {tier}")

        def elapsed(row):
            return row[case]["wall"] / row[case]["count"]

        seed = 2842026  # development309/analysis.py
    else:
        record = json.loads((folder / f"{case}.json").read_bytes())
        rounds = record["rounds"]
        if not record["complete"] or [r["index"] for r in rounds] != list(range(13)):
            raise ValueError(f"Incomplete study {study}/{case}")
        samples = [r["samples"] for r in rounds[1:]]  # Round zero traced dispatch.
        batch = len(record["prepared"]) if case == "tess" else record.get("builds", 1)

        def elapsed(row):
            return row["wall"] / batch

        seed = study * 10000 + 2026

    def times(arm):
        return np.array([elapsed(row[arm]) for row in samples])

    stock, scoped, repeat = map(times, ("stock", "current", "control"))
    n = len(samples)
    indices = np.random.default_rng(seed).integers(n, size=(10_000, n))

    def interval(ratios):
        return np.percentile(np.median(ratios[indices], axis=1), [2.5, 97.5])

    low, high = interval(stock / repeat)
    if not 0.95 <= low <= high <= 1.05:
        raise ValueError(f"Unstable stock control for {study}/{case}")
    ratios = stock / scoped
    low, high = interval(ratios)
    return dict(
        stock=median(stock) / 1e6,
        scoped=median(scoped) / 1e6,
        ratio=median(ratios),
        low=low,
        high=high,
    )


def chart(title, rows, mobile, *, seconds_at_ms=10000, stock_label="Astropy"):
    width, step, margin = (360, 112, 13) if mobile else (900, 78, 22)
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
        label(margin, 24 if mobile else 34, name, 15 if mobile else 19, bold=True)
        label(margin, 44 if mobile else 57, detail, 14 if mobile else 16, "sub")
        note = m.get("note", "No clear gain" if m["low"] <= 1 <= m["high"] else "")
        label(
            edge,
            26 if mobile else 45,
            f"{m['ratio']:.2f}×" if m["ratio"] is not None else "—",
            18 if mobile else 23,
            "sub" if note else "",
            bold=True,
            end=True,
        )
        if note:
            label(edge, 45 if mobile else 64, note, 13 if mobile else 15, "sub", end=True)
        longest = max(m["stock"], m["scoped"])
        for j, (key, backend) in enumerate([("stock", stock_label), ("scoped", "Rastropy")]):
            y = (56 if mobile else 20) + j * 25
            label(margin if mobile else 324, y + 12, backend, 14 if mobile else 17, key)
            bar = (148 if mobile else 220) * m[key] / longest
            start = 86 if mobile else 416
            svg.append(f'<rect x="{start}" y="{y}" width="{bar:.3f}" height="13" class="{key}"/>')
            # Keep the linear scale even for subpixel bars. Mark their true endpoints.
            if 0 < bar < 2:
                svg.append(f'<circle cx="{start + bar:.3f}" cy="{y + 6.5}" r="3.5" class="{key}"/>')
            # Use the same unit on both sides, including sub-millisecond calls.
            time = f"{m[key] / 1000:.3f} s" if longest >= seconds_at_ms else f"{m[key]:,.3f} ms"
            label(edge if mobile else 763, y + 12, time, 14 if mobile else 17, end=True)
        svg.append("</g>")
    return "\n".join([*svg, "</svg>", ""])


def check_description(readme, name, rows):
    if f'srcset="assets/{name}-mobile.svg"' not in readme:
        raise ValueError(f"Missing mobile figure for {name}")
    alt = re.search(rf'src="assets/{name}\.svg" alt="([^"]+)"', readme)
    if not alt or re.findall(r"[\d.]+×", alt[1]) != [f"{m['ratio']:.2f}×" for _, _, m in rows]:
        raise ValueError(f"Check the README alternative text for {name}")


def check_docs(figures):
    readme = (ROOT / "README.md").read_text()
    guide = (ROOT / "docs/benchmarks.md").read_text()
    section = guide.split("## Astropy methods and Rastropy scopes\n", 1)[1].split("\n## ", 1)[0]
    cells = [line.split(") | ", 1)[1] for line in section.splitlines() if line.startswith("| [")]
    expected = []
    for name, rows in figures.items():
        check_description(readme, name, rows)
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
    figures = {}
    for name, title, cases in [
        ("method-timings", "In-memory operations", METHODS),
        ("file-timings", "File to file", FILES),
        ("sdss-files", "SDSS · FITS to ECSV", SDSS_FILES),
        ("sdss-stats", "SDSS · 7,441 residuals", SDSS_STATS),
    ]:
        rows = [(label, detail, measurements(*key)) for label, detail, *key in cases]
        figures[name] = rows
        for mobile in (False, True):
            path = ROOT / "assets" / (name + ("-mobile" if mobile else "") + ".svg")
            content = chart(
                title, rows, mobile, seconds_at_ms=0 if name == "sdss-files" else 10000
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
