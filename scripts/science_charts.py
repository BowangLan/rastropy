"""Reconstruct the README light-curve chart from four original timing archives."""

import argparse
import hashlib
import json
from html import escape
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "docs/science"
REPO = "https://github.com/BowangLan/rastropy"
KELLER = "https://arxiv.org/abs/2105.14028"
SOURCES = {
    "notebook": ("353/kepler", "d5076344cbf90653b3cbad5a55ec6a1fd5d126a7b3bdde43ad3a6ed483b15ae7"),
    "candidates": (
        "355/holdout",
        "ad1cd10868e6c8b9d52eea5d08e76ac1722b532cc49b2d9a997148fdfcb56387",
    ),
    "blocks": ("294/super", "4a3ed42cc4940b69dd2e92a4b423b391f67988de142d7588d314d45d87cd302e"),
    "field": ("355/ztf", "976dc525da0b76e386c373752654ccaf508f92bde041c6896dd7f66f687fa30d"),
}
DETAIL = {
    "notebook": dict(
        title="Kepler-69 transit notebook",
        subtitle="Lightkurve · 17 cells and 9 plots",
        method="Lightkurve with Astropy and Matplotlib",
        clock=(
            "Start a fresh process, read the local files, search twice, draw the plots "
            "and shut down."
        ),
        changed=(
            "Rastropy accelerates period searches, clipping, binning, unit parsing, FITS "
            "access and automatic plot legend placement."
        ),
        evidence=(
            "The recorded numeric outputs and 9 plots matched. The checks cover selected "
            "observations in 17 cells. Full Python state remains unverified."
        ),
        limit=(
            "Imports, plotting and other work remain. The two searches form only part of this job."
        ),
        source="docs/benchmarks/development353/METHOD.md",
        link="docs/benchmarks/development353/README.md",
    ),
    "candidates": dict(
        title="ZTF white dwarf candidates",
        subtitle="64 objects · 512 periods · 1–40 days",
        method="BoxLeastSquares.power",
        clock=(
            "Start with selected ZTF measurements in memory. Build the grid, convert "
            "magnitudes to flux, search and return the best periods, masks and fitted "
            "models."
        ),
        changed=(
            "Rust checks occupied phase bins in order. Each candidate has 512 trial "
            "periods and five durations from 2 to 32 minutes."
        ),
        evidence=(
            "All recorded search fields, peak indices, masks, models, input checks and "
            "warnings agreed across the four configurations."
        ),
        limit=(
            "Keller et al. searched 0.004–0.1 days. These grids do not overlap. Neither "
            "survey completeness nor a speedup for that search follows from these "
            "timings."
        ),
        source="examples/short_transits.py",
        link="docs/benchmarks/development355/PROOF.md",
    ),
    "blocks": dict(
        title="Kepler-69 brightness changes",
        subtitle="58,938 points · FITS to ECSV",
        method="bayesian_blocks with Gaussian errors",
        clock=(
            "Read 17 local FITS files, normalize the quarters, fit one light curve and "
            "write the changing intervals to ECSV."
        ),
        changed=(
            "Rust skips candidate intervals that cannot win the fit. The combined "
            "measurement also accelerates access to FITS columns."
        ),
        evidence=(
            "Every visit matched the normalized input arrays, 328 edge values and "
            "complete ECSV file bytes. The same job with accelerated fitting and stock "
            "file access took 109 ms."
        ),
        limit=(
            "The same star supplied all 17 quarters. A quiet or short series can require "
            "very different work. Interpret changes across data gaps with care."
        ),
        source="examples/kepler_blocks.py",
        link="docs/benchmarks/development294/README.md",
    ),
    "field": dict(
        title="ZTF field 558 transit search",
        subtitle="32 stars · 2,048 periods · 1–10 days",
        method="BoxLeastSquares.power",
        clock=(
            "Start with selected ZTF measurements in memory. Build the grid, convert "
            "magnitudes to flux, search and return the best periods, masks and fitted "
            "models."
        ),
        changed=(
            "Rust checks occupied phase bins in order. Each star has 2,048 trial periods "
            "and five durations from 5 to 80 minutes."
        ),
        evidence=(
            "All recorded search fields, peak indices, masks, models, input checks and "
            "warnings agreed across the four configurations."
        ),
        limit=(
            "Reading and selecting the light curves is outside the clock. No independent "
            "label was used to score eclipse recovery here."
        ),
        source="benchmarks/transit_survey.py",
        link="docs/benchmarks/development355/PROOF.md",
    ),
}


def require(value, description):
    if not value:
        raise ValueError(description)


def read(key):
    name, digest = SOURCES[key]
    raw = (ROOT / f"docs/benchmarks/development{name}.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "changed timing archive " + key)
    return json.loads(raw)


def paired_records(key, d):
    """Return rows in stock, stock repeat, accelerated order, without warmups."""
    if key == "blocks":
        rounds = d["results"]["kepler"]["rounds"]
        require([r["warmup"] for r in rounds] == [True] + [False] * 12, "Kepler warmup")
        output = rounds[0]["samples"][0]["output"]
        require(output["series"][0][1] == [58938] and output["edges"][1] == [328], "Kepler shapes")
        for r in rounds:
            visits = r["samples"]
            require(sorted(v["arm"] for v in visits) == list("ABCD"), "Kepler pairing")
            require(all(v["output"] == output for v in visits), "series, edges or output bytes")
            if not r["warmup"]:
                times = {v["arm"]: v["timing"]["whole"][0] for v in visits}
                yield [times[k] for k in "ABD"]
        return

    names = ("stock", "control", "current")
    require(d["complete"], "incomplete")
    if key == "notebook":
        rounds = d["rounds"]
        require([r["index"] for r in rounds] == list(range(9)), "notebook indices")
        observation = rounds[0]["samples"]["stock"]["observation"]
        for r in rounds:
            samples = r["samples"]
            checks = r["checks"]["stock-current"]
            require(set(samples) == {*names, "previous"}, "notebook arms")
            require(
                all(v["observation"] == observation for v in samples.values()), "notebook state"
            )
            require(
                checks["selected_observations_match"]
                and not checks["different_observations"]
                and checks["inline_pngs_reference"] == 9,
                "cell observations",
            )
            if r["index"]:
                yield [samples[k]["elapsed_ns"] for k in names]
        return

    rows = d["series"]["super"]
    require(len(rows) == 36, "ZTF visits")
    for r in rows:
        for k in ("input", "output", "warnings", "versions"):
            require(r[k] == rows[0][k], "ZTF " + k)
    for i in range(9):
        samples = {v["arm"]: v for v in rows if v["index"] == i}
        require(set(samples) == {*names, "previous"}, "ZTF pairing")
        require(samples["current"]["calls"] == (32 if key == "field" else 64), "BLS dispatch")
        if i:
            yield [samples[k]["elapsed_ns"] for k in names]


def summarize(key):
    archive = SOURCES[key][0]
    d = read(key)
    if key in ("candidates", "field"):
        d = d[archive.split("/")[1]]
    n = 12 if key == "blocks" else 8
    seed = {"notebook": 2782026, "blocks": 2942026}.get(key, 3552026)
    clocks = np.asarray(list(paired_records(key, d)), dtype=np.float64)
    require(clocks.shape == (n, 3) and np.all(clocks > 0), "positive complete timings")
    stock, repeat, current = clocks.T
    indices = np.random.default_rng(seed).integers(0, n, (10000, n))

    def interval(a):
        lo, hi = np.percentile(np.median(a[indices], axis=1), [2.5, 97.5])
        return [float(np.median(a)), float(lo), float(hi)]

    control = interval(stock / repeat)
    require(0.95 <= control[1] <= control[2] <= 1.05, "stock control")
    return dict(
        id=key,
        **DETAIL[key],
        archive="docs/benchmarks/development" + archive + ".json",
        rounds=n,
        seed=seed,
        host=d["info"]["cpu"] if key == "blocks" else d["host"]["model"],
        run=d["info"]["run"] if key == "blocks" else d["job"],
        stock=float(np.median(stock)) / 1e9,
        repeat=float(np.median(repeat)) / 1e9,
        current=float(np.median(current)) / 1e9,
        control=control,
        speed=interval(stock / current),
        saved=interval((stock - current) / 1e9),
        times=(clocks / 1e9).tolist(),
    )


def data():
    return [summarize(k) for k in SOURCES]


def duration(v):
    return f"{v:.2f} s" if v >= 1 else (f"{v * 1000:.1f} ms" if v < 0.1 else f"{v * 1000:.0f} ms")


def svg(rows, small):
    """One true zero baseline. End markers keep the sub-second values legible."""
    w, pad, head, step, tail = (360, 14, 84, 131, 58) if small else (960, 24, 106, 90, 55)
    h = head + len(rows) * step + tail
    x, plot, end = (85, 166, 346) if small else (380, 281, 742)
    ticks = [0, 10, 20, 30]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" font-family="Arial, sans-serif">',
        "<title>Time per light-curve analysis in seconds</title>",
        "<desc>From zero to 35 seconds on every row. Shorter bars are faster. "
        "Elapsed times are medians. Time saved and speedup use paired runs. "
        + " ".join(
            f"{r['title']}. Astropy {duration(r['stock'])}, Rastropy {duration(r['current'])}."
            for r in rows
        )
        + "</desc>",
        """<style>
text{fill:#132b40;font-variant-numeric:tabular-nums}.muted{fill:#415e75}.bg{fill:#f7fafd}
.stock{fill:#315b96}.current{fill:#ac1846}.time{fill:#046653}
.guide{stroke:#d1dfea;stroke-width:1}.zero{stroke:#99afc2;stroke-width:1}
@media(prefers-color-scheme:dark){
text{fill:#f6f8fc}.muted{fill:#bfd1e4}.bg{fill:#101d2b}
.stock{fill:#97c2ff}.current{fill:#ff99b7}.time{fill:#72e0c5}
.guide{stroke:#35495d}.zero{stroke:#74889c}}
</style>""",
        f'<rect class="bg" width="{w}" height="{h}" rx="14"/>',
    ]

    def text(x, y, value, size, cls="", weight=400, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" class="{cls}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(value)}</text>'
        )

    def rule(y):
        out.append(f'<path class="guide" d="M{pad} {y}H{w - pad}"/>')

    text(pad, 29 if small else 36, "Time per light-curve analysis", 20 if small else 26, weight=700)
    text(
        pad,
        51 if small else 62,
        "Same scale for every job. Shorter bars are faster.",
        13 if small else 16,
        "muted",
    )
    if not small:
        text(w - pad, 36, "Kepler and ZTF   /   One logical CPU", 15, "muted", anchor="end")
        for pos, title, align in (
            (pad, "Input and task", "start"),
            (286, "Software", "start"),
            (end, "Elapsed", "end"),
            (848, "Saved", "end"),
            (w - pad, "Speedup", "end"),
        ):
            text(pos, 92, title, 14, "muted", 600, align)
    for tick in ticks:
        text(
            x + plot * tick / 35,
            head - 12,
            f"{tick} s",
            11 if small else 13,
            "muted",
            anchor="middle",
        )

    for i, row in enumerate(rows):
        top = head + i * step
        identifier = row["id"]
        out.append(
            f'<g id="{identifier}"><title>{escape(row["title"])}. '
            f"{row['saved'][0]:.2f} seconds saved per job.</title>"
        )
        rule(top)
        text(pad, top + (22 if small else 28), row["title"], 15 if small else 17, weight=700)
        text(pad, top + (41 if small else 50), row["subtitle"], 13 if small else 14, "muted")
        clock = {
            "notebook": "Files, searches and plots",
            "blocks": "File input, fit and export",
        }.get(identifier, "Search from memory")
        if not small:
            text(pad, top + 69, clock, 13, "muted")
        first = top + (62 if small else 32)
        for tick in ticks:
            at = x + plot * tick / 35
            out.append(
                f'<path class="{"zero" if tick == 0 else "guide"}" '
                f'd="M{at:.3f} {first - 15}v{44 if small else 53}"/>'
            )
        for j, (key, name) in enumerate([("stock", "Astropy"), ("current", "Rastropy")]):
            t = row[key]
            require(0 < t < 35, "seconds axis")
            width = plot * t / 35
            baseline = first + j * (23 if small else 32)
            offset = baseline - (4 if small else 5)
            text(pad if small else 286, baseline, name, 13 if small else 15, key, 600)
            out.extend(
                [
                    f'<rect class="{key}" x="{x}" y="{offset - (5 if small else 6)}" '
                    f'width="{width:.7f}" height="{10 if small else 12}"/>',
                    f'<circle class="{key}" cx="{x + width:.7f}" cy="{offset}" r="3"/>',
                ]
            )
            text(end, baseline, duration(t), 14 if small else 15, key, 700, "end")
        gain = f"{row['speed'][0]:.2f}×"
        saved = f"{row['saved'][0]:.2f} s"
        if small:
            text(pad, top + 113, clock, 12, "muted")
            text(w - pad, top + 113, saved + " saved · " + gain, 13, "time", 700, "end")
        else:
            text(848, top + 50, saved, 18, "time", 700, "end")
            text(w - pad, top + 50, gain, 18, weight=700, anchor="end")
        out.append("</g>")
    y = head + step * len(rows)
    rule(y)
    for i, note in enumerate(
        (
            "Elapsed times are medians across 8 or 12 rounds.",
            "Savings and speedups use matched runs.",
        )
    ):
        text(pad, y + 22 + 18 * i, note, 12 if small else 14, "muted")
    if not small:
        text(
            w - pad,
            y + 31,
            "Workloads and machines differ between rows.",
            14,
            "muted",
            anchor="end",
        )
    out.append("</svg>")
    raw = "\n".join(out) + "\n"
    ElementTree.fromstring(raw)
    return raw


def table(rows):
    result = [
        "# Time saved on four light-curve analyses",
        "",
        "[Research priorities](../research-priorities.md) · [Download the interactive chart]"
        "(https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/science/compare.html)"
        " · [All ten project workflows](../workflow-timings.md)",
        "",
        "Both Kepler jobs use observations of Kepler-69. One finds changes in",
        "brightness. The other runs a full Lightkurve transit notebook. The",
        "two ZTF jobs start after data selection. Read the clocks within",
        "each row. These jobs ran on different hosts, each on one logical CPU.",
        "",
        "<picture>",
        '  <source media="(max-width: 640px)" srcset="light-curves-mobile.svg">',
        '  <img src="light-curves.svg" alt="Elapsed times, savings and speedups as tabulated.">',
        "</picture>",
        "",
        "Elapsed times are medians. For savings, subtract the Rastropy time",
        "from the original time in each round, then take the median. For",
        "speedup, take the median of the ratios within rounds. Rounded medians",
        "can give slightly different arithmetic. Brackets show 95% paired",
        "bootstrap intervals.",
        "",
        "| Job | Rounds | Original | Rastropy | Seconds saved | Speedup |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        t, lo, hi = row["saved"]
        v, a, b = row["speed"]
        result.append(
            f"| [{row['title']}](../{row['archive'][5:]}) | {row['rounds']} | "
            f"{duration(row['stock'])} | {duration(row['current'])} | "
            f"{t:.2f} [{lo:.2f}, {hi:.2f}] | {v:.2f}× [{a:.2f}, {b:.2f}] |"
        )
    result.extend(
        [
            "",
            "These are four selected jobs from three studies. The notebook is",
            "the only one of these four that carries a vote in the ten-project",
            "sample. They do not estimate the share of astronomers who benefit.",
            "",
            "## What does the ZTF result tell us about eclipse recovery?",
            "",
            f"[Keller et al. (2022)]({KELLER}) ran Astropy’s box least squares",
            "search for 16,916 sources on 32 cores. Their approximately week-long",
            "calculation covered 0.004–0.1 days with uniform frequency spacing.",
            "The 512-period candidate test here runs from 1 to 40 days.",
            "It cannot determine the time needed for the published search, the",
            "number of additional sources that could be searched, or how many",
            "eclipses the extra work might reveal.",
        "",
        "The [separate million-period tests](../benchmarks/keller-bls/README.md)",
        "compare Astropy with Rust on two injections and one published binary.",
        "The J1637 result illustrates how two peaks with identical power and",
        "identical selected observations can fall on opposite sides of a",
        "period-recovery tolerance.",
        ]
    )
    for r in rows:
        control, left, right = r["control"]
        result.extend(
            [
                "",
                f"## {r['title']}",
                "",
                f"**{r['method']}** · {r['subtitle']}",
                "",
                r["clock"],
                r["changed"],
                "",
                r["evidence"],
                r["limit"],
                "",
                f"{r['host']}. The repeated original job took {duration(r['repeat'])}.",
                f"The original-to-repeat ratio was {control:.3f}× [{left:.3f}, {right:.3f}].",
                "",
                f"[Method and checks](../../{r['link']}) · [Source](../../{r['source']}) · "
                f"[Rounds](../../{r['archive']}) · [Run]({REPO}/actions/runs/{r['run']})",
            ]
        )
    result.extend(
        [
            "",
            "## Reconstruction",
            "",
            "The [generator](../../scripts/science_charts.py) checks all four",
            "file hashes, excludes only the archived warmups, and checks the",
            "recorded outputs before reconstructing the timed pairs. It repeats",
            "each original resampling scheme with 10,000 draws of whole rounds.",
            "The same draws yield the new intervals for time saved. Each interval",
            "for the original-to-repeat ratio falls inside 0.95–1.05. This check",
            "cannot rule out shared drift or uncertainty across hosts and targets.",
            "",
            "From the repository root, run",
            "",
            "```sh",
            "uv run --locked --no-sync python -B -m scripts.science_charts --check",
            "uv run --locked --no-sync python -B -m pytest -q tests/test_science_charts.py",
            "```",
        ]
    )
    return "\n".join(result) + "\n"


def interactive(rows):
    payload = json.dumps(rows, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    template = Path(__file__).with_name("science_chart.html").read_text()
    require(template.count("@TIMINGS@") == 1, "template")
    return template.replace("@TIMINGS@", payload)


def files():
    rows = data()
    return {
        "README.md": table(rows),
        "light-curves.svg": svg(rows, False),
        "light-curves-mobile.svg": svg(rows, True),
        "compare.html": interactive(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for name, output in files().items():
        target = FOLDER / name
        if check:
            require(target.read_bytes() == output.encode(), f"stale {target}")
        else:
            target.write_bytes(output.encode())
        print(target.relative_to(ROOT))
