"""Build the project overview and its accessible table from the archived clocks."""

import argparse
import json
from pathlib import Path
from statistics import mean
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
# One entry per project, including the two limited replays. The ledger fixes the denominator.
PROJECTS = [
    ("lenstronomy", "Three-lens cosmology", 298, "notebook", 10),
    ("ccdproc", "Detector calibration", 313, "guide", 32),
    ("Gammapy", "Crab gamma-ray spectrum", 314, "slot", 8),
    ("reproject", "Eight-tile M17 mosaic", 311, "super", 8),
    ("Lightkurve", "Kepler-69 transit search", 299, "kepler", 8),
    ("SunPy", "Solar image reprojection", 310, "measurements", 8),
    ("Specutils", "SDSS equivalent width", 268, "measurements", 21),
    ("photutils", "Aperture photometry", 296, "guide", 20),
    ("Astroplan", "Corrected schedule", 282, "adapted", 8),
    ("spectral-cube", "H I maps only", 300, "tutorial", 8),
]
LIMITED = {"Astroplan", "spectral-cube"}
SEED_STUDY = {298: 297, 299: 278, 313: 284}


def clocks(study, case, n):
    folder = DOCS / f"benchmarks/development{study}"

    def load(stem):
        return json.loads((folder / (stem + ".json")).read_bytes())

    if study == 314:
        # Each slot ran on its own host. Include scope entry and exit.
        for i in range(n):
            timed = {v["role"]: v for v in load(f"slot{i}")["results"] if v["phase"] == "timed"}
            for role in ("stock", "current", "control"):
                if len(timed[role]["times"]) != 109:
                    raise ValueError("Incomplete Gammapy observation")
            yield [sum(t[0] for t in timed[r]["times"]) for r in ("stock", "current", "control")]
        return

    data = load(case)
    if study == 268:
        record = data["records"][0]
        if record["case"] != "specutils_quickstart" or record["status"] != "passed":
            raise ValueError("Wrong Specutils case")
        names = ("astropy", "rastropy", "astropy_control")
        for row in zip(*(record["timings"][k]["seconds"] for k in names), strict=True):
            yield [t * 1e9 for t in row]
        return
    if study == 313:
        for row in data["guide"]["samples"]:
            yield [
                mean(v["wall"] for v in row["arms"][k]["reduction"])
                for k in ("stock", "current", "control")
            ]
        return
    if study == 282:
        for index in range(1, n + 1):
            times = {v["arm"]: v["elapsed_ns"] for v in data["records"] if v["round"] == index}
            yield [times[k] for k in ("stock", "current", "control")]
        return

    def elapsed(v):
        if study == 311:
            return v["clocks"]["wall"]
        if study == 310:
            return v["series"]["gallery"]["wall_ns"]
        if study == 300:
            return v["rows"]["guide"]["ns"]["total"]
        if study == 299:
            return v["elapsed_ns"]
        return v["wall"]

    # Round zero traces dispatch and validates results.
    for row in data["rounds"][1:]:
        samples = row["samples" if study in (299, 300) else "entries"]
        scoped = "serial" if study == 298 else "current"
        yield [elapsed(samples[k]) for k in ("stock", scoped, "control")]


def compare(study, case, n):
    values = np.asarray(list(clocks(study, case, n)), dtype=float)
    if values.shape != (n, 3) or not np.all(np.isfinite(values) & (values > 0)):
        raise ValueError(f"Invalid measurements in {study}")
    stock, scoped, repeat = values.T
    # Preserve each original report's estimator, seed, number of resamples and pairing.
    seed = 20261215 if study == 268 else SEED_STUDY.get(study, study) * 10000 + 2026
    idx = np.random.default_rng(seed).integers(n, size=(2000 if study == 268 else 10000, n))

    def ratio(b):
        if study == 268:
            point = np.median(stock) / np.median(b)
            draws = np.median(stock[idx], axis=1) / np.median(b[idx], axis=1)
        else:
            paired = stock / b
            point = np.median(paired)
            draws = np.median(paired[idx], axis=1)
        return map(float, [point, *np.percentile(draws, [2.5, 97.5])])

    speed, low, high = ratio(scoped)
    control, left, right = ratio(repeat)
    return dict(
        stock=float(np.median(stock)) / 1e9,
        scoped=float(np.median(scoped)) / 1e9,
        ratio=speed,
        low=low,
        high=high,
        stable=0.95 <= left <= right <= 1.05,
        control=control,
        left=left,
        right=right,
    )


def projects():
    ledger = json.loads((DOCS / "workflow-notes/project-results.json").read_bytes())
    by_name = {p["project"]: p for p in ledger["projects"]}
    if (
        by_name.keys() != {p[0] for p in PROJECTS}
        or len(PROJECTS) != ledger["engineering_denominator"]
        or len(PROJECTS) != len(by_name)
    ):
        raise ValueError("Project selection changed")
    for name, detail, study, case, n in PROJECTS:
        row = compare(study, case, n)
        if by_name[name]["qualified_100x_vote"] != (
            name not in LIMITED and row["stable"] and row["low"] >= 100
        ):
            raise ValueError(f"Review qualification for {name}")
        yield dict(name=name, detail=detail, study=study, rounds=n, **row)


def elapsed(row, arm):
    if row["stock"] < 1:
        return f"{1000 * row[arm]:.2f} ms"
    return f"{row[arm]:.2f} s"


def svg(rows, mobile):
    w, margin, step, header = (360, 13, 92, 40) if mobile else (900, 22, 59, 44)
    h = header * 2 + step * len(rows) + 6
    end = w - margin
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" font-family="Arial, sans-serif" role="img">',
        "<title>How long do the ten selected astronomy projects take?</title>",
        "<desc>Compare elapsed time within a row. Shorter is faster. "
        "The final two projects have limited replays.</desc>",
        """<style>
text{fill:#172337;font-variant-numeric:tabular-nums}
.bg{fill:#f6f8fb}.rule{stroke:#d7dee8}.sub{fill:#485972}.band{fill:#e8eef6}
.stock{fill:#465e80}.scoped{fill:#c41747}
@media(prefers-color-scheme:dark){
text{fill:#eff4fa}.bg{fill:#161e2b}.rule{stroke:#334155}.sub{fill:#b5c3d7}
.stock{fill:#9db5d6}.scoped{fill:#ff7697}.band{fill:#223047}}
</style>""",
        '<rect width="100%" height="100%" rx="12" class="bg"/>',
    ]

    def text(x, y, value, size, style="", bold=False, right=False):
        anchor = "end" if right else "start"
        weight = 700 if bold else 400
        lines.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'class="{style}" text-anchor="{anchor}">{escape(value)}</text>'
        )

    y = 0
    for limited in (False, True):
        if limited:
            lines.append(f'<rect y="{y}" width="{w}" height="{header}" class="band"/>')
        title = "Adapted or partial runs" if limited else "Project workflows"
        text(margin, y + 27, title, 16 if mobile else 18, bold=True)
        if not mobile:
            text(434, y + 27, "Elapsed time", 16, "sub", right=True)
            text(580, y + 27, "Stock", 17, "stock", True, True)
            text(722, y + 27, "Rastropy", 17, "scoped", True, True)
        text(end, y + 27, "Speedup", 15 if mobile else 17, "sub", True, True)
        y += header
        for r in rows:
            if (r["name"] in LIMITED) != limited:
                continue
            lines.append(f'<g transform="translate(0,{y})">')
            lines.append(f'<line x1="{margin}" x2="{end}" y1="0" y2="0" class="rule"/>')
            text(margin, 21 if mobile else 24, r["name"], 16 if mobile else 18, bold=True)
            text(margin, 40 if mobile else 45, r["detail"], 14 if mobile else 16, "sub")
            note = "Inconclusive" if not r["stable"] else "No gain" if r["ratio"] < 1 else ""
            text(
                end,
                22 if mobile else 27 if note else 37,
                f"{r['ratio']:.2f}×",
                19 if mobile else 22,
                "sub" if note else "",
                True,
                True,
            )
            if note:
                text(end, 40 if mobile else 46, note, 13 if mobile else 15, "sub", right=True)
            longest = max(r["stock"], r["scoped"])
            for i, (arm, label) in enumerate([("stock", "Stock"), ("scoped", "Rastropy")]):
                x = 86 if mobile else 244
                top = 50 + 20 * i if mobile else 15 + 17 * i
                length = (158 if mobile else 190) * r[arm] / longest
                lines.append(
                    f'<rect x="{x}" y="{top}" width="{length:.3f}" height="11" '
                    f'rx="1" class="{arm}"/>'
                )
                if length < 2:
                    lines.append(
                        f'<circle cx="{x + length:.3f}" cy="{top + 5.5}" r="3" class="{arm}"/>'
                    )
                if mobile:
                    text(margin, top + 11, label, 14, arm)
                text(
                    end if mobile else 580 + 142 * i,
                    top + 11 if mobile else 36,
                    elapsed(r, arm),
                    14 if mobile else 18,
                    arm,
                    right=True,
                )
            lines.append("</g>")
            y += step
    return "\n".join([*lines, "</svg>", ""])


def table(rows):
    lines = [
        """# Astropy and Rastropy across ten projects

[Project selection](workflow-mix.md#selection-and-scoring-rules) ·
[Individual methods](benchmarks.md#astropy-methods-and-rastropy-scopes) ·
[Rebuild these comparisons](../scripts/workflow_charts.py)

Each link opens the corresponding timing report. Both columns use the
same downstream package and inputs within a row. Stock runs the
original packages, including Astropy. Rastropy enables selected Rust
optimizations in Astropy or the downstream package.
Compare within rows because the machines, versions and timing boundaries
vary. The ten projects have equal weight. No survey establishes their
frequency among astronomers.

Times are medians. Speedup is stock elapsed time divided by accelerated
time within each round, then summarized by the median. A value of 2×
means half the time. The control repeats stock in a separate process.
Brackets give 95% bootstrap intervals. The chart uses the single-worker
lensing run and excludes timing for individual steps."""
    ]

    for limited in (False, True):
        lines.append("\n## " + ("Adapted or partial runs" if limited else "Project workflows"))
        lines.extend(
            [
                "",
                "| Project | Task | Rounds | Stock | Rastropy | Speedup | Stock / repeat |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for r in rows:
            if (r["name"] in LIMITED) != limited:
                continue
            lines.append(
                f"| [{r['name']}](benchmarks/development{r['study']}/REPORT.md) | "
                f"{r['detail']} | {r['rounds']} | {elapsed(r, 'stock')} | {elapsed(r, 'scoped')} | "
                f"{r['ratio']:.3f}× [{r['low']:.3f}, {r['high']:.3f}] | "
                f"{r['control']:.3f}× [{r['left']:.3f}, {r['right']:.3f}] |"
            )
    lines.append("""
The original [Astroplan tutorial](benchmarks/development282/SCHEDULE.md)
fails. We timed a corrected version. The [spectral-cube run](benchmarks/development300/README.md)
stops at the H I velocity plot. The separate Herschel comparison used
a different observation and had unstable stock timings. Neither row
can earn a 100× vote.

## How to read the uncertainty

The [Specutils report](benchmarks/development268/REPORT.md) predates the
stricter control rule. It divides the two medians and uses 2,000 paired
resamples. Its control interval extends past 1.05, so treat its speedup
as inconclusive here. The other rows use 10,000 resamples of paired
rounds. The control interval must fit inside 0.95–1.05 to count a gain.

Only the three-lens notebook clears the 100× threshold with a lower
confidence bound above 100. Each project compares selected observations
with the reference. Full object state and equivalence across all inputs
remain unproved. Follow each report for its scope and limitations.

Run `uv run --locked python scripts/workflow_charts.py --check` to
recompute both figures and this table from the archived measurements.""")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = list(projects())
    files = {
        ROOT / "assets/workflow-timings.svg": svg(rows, False),
        ROOT / "assets/workflow-timings-mobile.svg": svg(rows, True),
        DOCS / "workflow-timings.md": table(rows),
    }
    for file, data in files.items():
        if args.check:
            if file.read_bytes() != data.encode():
                raise SystemExit(f"Stale {file.name}. Run uv run python scripts/workflow_charts.py")
        else:
            file.write_bytes(data.encode())

    if args.check:
        readme = (ROOT / "README.md").read_text()
        alt = ", ".join(f"{r['name']} {r['ratio']:.2f}×" for r in rows)
        if alt not in readme or not all(str(f.relative_to(ROOT)) in readme for f in files):
            raise SystemExit("Update README project chart, alternative text and details link")
        if [r["name"] for r in rows if not r["stable"]] != ["Specutils"]:
            raise SystemExit("Review stock controls and annotations")


if __name__ == "__main__":
    main()
