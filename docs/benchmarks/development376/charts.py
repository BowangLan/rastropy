"""Linear, labeled time comparisons for GitHub and the unsigned FITS explorer."""

import argparse
import json
import re
from html import escape
from xml.etree import ElementTree as XML

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.charts import show
from docs.benchmarks.development376.analysis import data
from docs.benchmarks.development376.snippets import PAIRS, description, example
from docs.benchmarks.development376.tasks import HERE, TASKS

JWST = ("jwst", "jwst_copy", "jwst_headers", "flags", "jwst_five")
M13 = ("m13", "m13_copy", "m13_headers", "stack")
CCD = ("vv124", "bias6", "bias6_copy", "mean6")
NIGHT = ("all24", "all24_copy", "qc24")
CHARTS = {
    "overview": (
        "Unsigned FITS images",
        "Same fits.getdata calls · four different jobs",
        ("jwst", "jwst_five", "stack", "qc24"),
    ),
    "jwst": ("JWST quality flags", "15 NIRSpec exposures · DQ is extension 3", JWST),
    "m13": ("M13 in blue light", "Five images · 7.24 million pixels", M13),
    "bias": ("Palomar CCD frames", "VV124 science frame and six bias images", CCD),
    "night": ("24 Palomar exposures", "24 frames · 206.07 million pixels", NIGHT),
    "prior": (
        "Which FITS scope?",
        "General FITS vs. unsigned getdata",
        ("jwst", "flags", "jwst_five", "stack", "bias6", "qc24"),
    ),
    "plain": (
        "Enable unsigned decoding?",
        "Default getdata vs. unsigned getdata",
        ("jwst", "jwst_copy", "jwst_five", "m13", "bias6", "all24"),
    ),
}
SHORT = {
    "m13": "Five images",
    "m13_copy": "Mapping off",
    "m13_headers": "With headers",
    "stack": "Sum and save",
    "jwst": "Read quality flags",
    "jwst_copy": "Mapping off",
    "jwst_headers": "With headers",
    "flags": "Count bad pixels",
    "jwst_five": "All five planes",
    "vv124": "One science frame",
    "bias6": "Read six biases",
    "bias6_copy": "Mapping off",
    "mean6": "Mean and save",
    "all24": "Read 24 frames",
    "all24_copy": "Mapping off",
    "qc24": "Min, max and mean",
}


def names(which):
    if which == "prior":
        return ("prior", "current"), ("General", "Unsigned")
    if which == "plain":
        return ("plain", "current"), ("Default", "Unsigned")
    return ("stock", "current"), ("Astropy", "Rastropy")


def messages(which, k, row):
    if which in ("overview", "prior", "plain"):
        file = "JWST" if k in JWST else "M13" if k in M13 else "Palomar"
        detail = f"{file} · {row['count']} files"
    else:
        detail = f"{row['pixels'] / 1e6:.2f} million pixels"
        if k == "jwst_five":
            detail = "60 mapped · 15 DQ"
        if k == "bias6_copy":
            detail = "Six biases · 51.52 MP"
    return SHORT[k], detail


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
.stock{fill:#385e93}.current{fill:#b11a47}.plain{fill:#087569}.prior{fill:#754795}
@media(prefers-color-scheme:dark){
text{fill:#eef5ff}.bg{fill:#151f2d}.sub{fill:#bdcfe5}.rule{stroke:#3a526d}.track{fill:#2b3d53}
.stock{fill:#a0c6fa}.current{fill:#ff98b1}.plain{fill:#69d8c5}.prior{fill:#d6b3ff}}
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
        caption,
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
        pair, methods = names(which)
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
            "Rust locates and decodes the unsigned pixels."
            if small
            else "Uses accelerate_fits_getdata(unsigned=True). Mapped reads can be lazy."
        )
    text(pad, y + 21, note, 12 if small else 14, "sub")
    text(pad, y + 41, note2, 12 if small else 14, "sub")
    parts.append("</svg>")
    value = "\n".join(parts) + "\n"
    root = XML.fromstring(value)
    require([g.attrib["id"] for g in root.findall("{*}g")] == list(subset), "chart order")
    return value


def build(stats, other, replica):
    require(tuple(stats) == tuple(other) == tuple(replica) == tuple(TASKS), "tasks")
    for which in CHARTS:
        for small in (False, True):
            yield HERE / (which + ("-mobile" if small else "") + ".svg"), svg(stats, which, small)
    groups = {
        k: dict(
            v,
            examples={choice: example(k, choice) for choice in PAIRS},
            detail=description(k),
            second={field: other[k][field] for field in ("times", "checks", "scores")},
            replica={field: replica[k][field] for field in ("times", "checks", "scores")},
        )
        for k, v in stats.items()
    }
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
    for path, content in build(data(), data("second"), data("repeat")):
        if args.check:
            require(path.read_text() == content, f"stale {path}")
        else:
            path.write_text(content)
