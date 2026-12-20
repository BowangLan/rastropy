"""Linear, labeled time comparisons for GitHub and the interactive ZScale page."""

import argparse
import json
import re
from html import escape
from xml.etree import ElementTree as XML

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.charts import show
from docs.benchmarks.development375.analysis import data
from docs.benchmarks.development375.snippets import description, example
from docs.benchmarks.development375.tasks import HERE, SHEETS, TASKS

SIX = ("bias6", "sheet_bias6", "each6", "sheet_each6")
INT = ("horse", "vv124", "flat3", "dark3", "bias6", "all24")
FLOAT = ("hst", "hst_masked", "tess", "tess_cube")
OTHER = ("vv124", "bias6", "all24", "hst_masked", "tess_cube")
CHARTS = {
    "overview": ("Six Palomar bias frames", "ZScaleInterval.get_limits", SIX),
    "integer": ("Integer images", "ZScale limits in memory", INT),
    "float": ("Floating-point images", "ZScale limits in memory", FLOAT),
    "previews": ("From FITS to PNG", "Read, fit, map, save", tuple(SHEETS)),
    "manual": ("Can a NumPy slice do it?", "Explicit slice vs. Rust sample", OTHER),
    "fits": ("What does ZScale add?", "FITS alone vs. both scopes", tuple(SHEETS)),
}
SHORT = {
    "horse": "Horsehead",
    "vv124": "VV124",
    "flat3": "Three flats",
    "dark3": "Three darks",
    "bias6": "Six biases",
    "all24": "Mixed set · stress test",
    "each6": "Six biases · separate",
    "each24": "Mixed set · separate",
    "hst": "Hubble ACS",
    "hst_masked": "Hubble ACS · masked",
    "tess": "TESS · one image",
    "tess_cube": "TESS · ten images",
}


def names(which, tier):
    if which == "manual":
        return ("manual", "current"), ("NumPy slice", "Rastropy")
    if which == "fits":
        return ("prior", "combo"), ("FITS only", "Both scopes")
    return ("stock", "combo" if tier in SHEETS else "current"), ("Astropy", "Rastropy")


def messages(which, k, row):
    scope = "FITS to PNG" if row["sheet"] else "In memory"
    cuts = "One shared range" if row["calls"] == 1 else "Six separate ranges"
    if which == "overview":
        return cuts, scope
    pixels = f"{row['pixels'] / 1e6:.2f} MP"
    count = row["calls"]
    count_label = "1 fit" if count == 1 else f"{count} fits"
    return SHORT[SHEETS.get(k, k)], f"{pixels} · {count_label}"


def labels(score):
    if not score["stable"]:
        return "—", "Repeat failed"
    return f"{score['paired'][0]:.2f}×", score["decision"].replace("Inconclusive", "Uncertain")


def svg(rows, which, small):
    title, caption, subset = CHARTS[which]
    w, pad, head, stride, tail = (360, 13, 81, 114, 55) if small else (920, 24, 111, 91, 59)
    x, span, clock, mid = (98, 158, 347, 297) if small else (352, 304, 761, 844)
    height = head + len(subset) * stride + tail
    size = 13 if small else 16
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{height}" '
        f'viewBox="0 0 {w} {height}" role="img" font-family="Arial, sans-serif">',
        f"<title>{escape(title)} · {escape(caption)}</title>",
        "<desc>Compare median times within each row. Shorter is faster. The multiplier is "
        "the median of paired ratios, with one scale per task. Dots mark very short bars.</desc>",
        """<style>
text{fill:#172e4a;font-variant-numeric:tabular-nums}
.bg{fill:#f7f9fc}.sub{fill:#49617b}.rule{stroke:#d1dfea}.track{fill:#e1eaf3}
.stock{fill:#385e93}.current,.combo{fill:#b11a47}.manual{fill:#087569}.prior{fill:#754795}
@media(prefers-color-scheme:dark){
text{fill:#eef5ff}.bg{fill:#151f2d}.sub{fill:#bdcfe5}.rule{stroke:#3a526d}.track{fill:#2b3d53}
.stock{fill:#a0c6fa}.current,.combo{fill:#ff98b1}.manual{fill:#69d8c5}.prior{fill:#d6b3ff}}
</style>""",
        f'<rect class="bg" width="{w}" height="{height}" rx="13"/>',
    ]

    def text(x, y, string, pt=size, cls="", weight=400, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{pt}" font-weight="{weight}" '
            f'class="{cls}" text-anchor="{anchor}">{escape(string)}</text>'
        )

    def rule(y):
        parts.append(f'<path class="rule" d="M{pad} {y}H{w - pad}"/>')

    def bar(side, name, ms, peak, y):
        width = span * ms / peak
        text(pad if small else 232, y, name, size, side, 700)
        parts.append(
            f'<rect class="track" x="{x}" y="{y - 11}" width="{span}" height="12" rx="2"/>'
        )
        parts.append(
            f'<rect class="{side}" x="{x}" y="{y - 11}" width="{width:.6f}" height="12" rx="2"/>'
        )
        if width < 2:
            parts.append(f'<circle class="{side}" cx="{x + width:.6f}" cy="{y - 5}" r="2.5"/>')
        text(clock, y, show(ms), size, anchor="end")

    text(pad, 29 if small else 35, title, 19 if small else 25, weight=700)
    text(
        pad,
        51 if small else 61,
        caption + ("  ·  51.52 MP" if which == "overview" else ""),
        size,
        "sub",
    )
    if small:
        text(pad, 70, "Shorter bars are faster within each row.", 12, "sub")
    else:
        text(w - pad, 34, "Astropy 7.2.4   /   Rastropy 0.13.0", 15, "sub", anchor="end")
        for pos, name, anchor in (
            (pad, "Workload", "start"),
            (232, "Method", "start"),
            (x, "Median time · shorter is faster", "start"),
            (clock, "Time", "end"),
            (mid, "Speed", "middle"),
        ):
            text(pos, 94, name, 15, "sub", anchor=anchor)
    for i, tier in enumerate(subset):
        row = rows[tier]
        y = head + stride * i
        pair, methods = names(which, tier)
        value, decision = labels(row["scores"]["-".join(pair)])
        label, unit = messages(which, tier, row)
        times = [row["times"][key] for key in pair]
        parts.append(f'<g id="{tier}">')
        rule(y)
        text(pad, y + (24 if small else 37), label, 15 if small else 18, weight=700)
        text(pad, y + (43 if small else 60), unit, size, "sub")
        text(
            mid, y + (24 if small else 39), value, 18 if small else 21, weight=700, anchor="middle"
        )
        text(mid, y + (43 if small else 61), decision, 11 if small else 14, "sub", anchor="middle")
        for j, (side, method, ms) in enumerate(zip(pair, methods, times, strict=True)):
            bar(side, method, ms, max(times), y + (69 if small else 38) + j * 26)
        parts.append("</g>")
    y = height - tail
    rule(y)
    note = "Paired speedup · one time scale per row"
    note2 = "A dot marks a very short bar. A dash means a failed repeat check."
    if small:
        note2 = "Dot = short bar. Dash = repeat check failed."
    if which == "overview":
        note2 = (
            "Full job uses both FITS and ZScale scopes."
            if small
            else (
                "In memory uses ZScale alone. FITS to PNG uses both scopes. Dots mark short bars."
            )
        )
    text(pad, y + 21, note, 12 if small else 14, "sub")
    text(pad, y + 41, note2, 12 if small else 14, "sub")
    parts.append("</svg>")
    value = "\n".join(parts) + "\n"
    root = XML.fromstring(value)
    require([g.attrib["id"] for g in root.findall("{*}g")] == list(subset), "chart order")
    return value


def build(stats):
    require(tuple(stats) == tuple(TASKS), "tasks")
    for which in CHARTS:
        for small in (False, True):
            yield HERE / (which + ("-mobile" if small else "") + ".svg"), svg(stats, which, small)
    groups = {k: dict(v, example=example(k), detail=description(k)) for k, v in stats.items()}
    html = HERE / "compare.html"
    payload = json.dumps(groups, allow_nan=False, ensure_ascii=False, indent=2).replace(
        "<", r"\u003c"
    )
    result, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        html.read_text(),
        flags=re.S,
    )
    require(n == 1, "data slot")
    yield html, result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            require(path.read_text() == content, f"stale {path}")
        else:
            path.write_text(content)
