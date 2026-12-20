"""Chart matched FITS methods on an independent linear time scale per task."""

import argparse
import json
import re
from html import escape
from xml.etree import ElementTree

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.charts import show
from docs.benchmarks.development374.analysis import data
from docs.benchmarks.development374.snippets import description, example
from docs.benchmarks.development374.study import HERE, TASKS

# Each ordered pair names the baseline and the compared method.
PAIR = (("stock", "current"), ("single", "direct"))
STYLE = (("stock", "single"), ("current", "direct"))
GENERAL = (("stock", "prior"), ("stock", "current"))
OVERVIEW = ("jwst_first", "jwst_pair", "jwst_five")
VIEW = {
    "overview": (PAIR, "JWST · one, two or five planes", OVERVIEW),
    "hubble": (PAIR, "Horsehead and Hubble", TASKS[:4]),
    "mission": (PAIR, "JWST and TESS", TASKS[4:10]),
    "pixels": (PAIR, "Using the pixels", TASKS[10:]),
    "strategy": (STYLE, "Open once or read separately", ("chips", "wfc", "jwst_pair", "jwst_five")),
    "scopes": (GENERAL, "One open per file", ("jwst_first", "crop", "m13", "stack")),
}
SHORT = dict(
    horse="Horsehead · primary",
    hst_first="Hubble · first science image",
    chips="Hubble · both detectors",
    wfc="Hubble · both SCI, ERR, DQ sets",
    jwst_first="JWST · science",
    jwst_pair="JWST · science and error",
    jwst_five="JWST · all five image planes",
    jwst_headers="JWST · image and header",
    tess_first="TESS · science",
    tess_headers="TESS · image and header",
    tess_copy="TESS · copy all pixels",
    flags="Hubble · count flags",
    crop="TESS · write a cutout cube",
    m13="M13 · convert five images",
    stack="M13 · add and write",
)
NAMES = dict(stock="Astropy", single="Astropy", current="Rastropy", direct="Rastropy", prior="FITS")
API = dict(stock="open", current="open", single="getdata", direct="getdata", prior="open")


def chart_rows(groups):
    require(tuple(SHORT) == tuple(groups) == TASKS, "all tasks")
    return {
        k: dict(row, short=SHORT[k], example=example(k), detail=description(k))
        for k, row in groups.items()
    }


def labels(pair, view):
    a, b = pair
    if view == STYLE:
        return NAMES[a], API[a], API[b]
    if view == GENERAL:
        return "General" if b == "prior" else "Lazy", NAMES[a], NAMES["current"]
    return "fits." + API[a], NAMES[a], NAMES[b]


def svg(groups, view, small, title):
    w, pad, head, gap, stride, tail = (
        (360, 10, 86, 47, 150, 54) if small else (900, 24, 99, 54, 171, 43)
    )
    x, span, clock, method = (136, 85, 292, 78) if small else (260, 390, 762, 152)
    ax = x + span
    high = head + stride * len(groups)
    h, right = high + tail, w - pad
    ratio = w - (34 if small else 72)
    size = 12 if small else 16
    note = {
        PAIR: "Speed vs. Astropy for the same call",
        STYLE: "Speed of getdata vs. open",
        GENERAL: "Scope speed vs. Astropy",
    }[view]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" font-family="Arial, sans-serif" role="img">',
        f"<title>{escape(title)} · {escape(note)}</title>",
        "<desc>Shorter bars indicate faster reads. Times are medians. Speedups "
        "are medians of paired ratios. Each task has its own linear scale.</desc>",
        """<style>
text {fill:#142b45;font-variant-numeric:tabular-nums}
.bg{fill:#f7f9fc}.sub{fill:#465c73}.rule{stroke:#d2deea}.track{fill:#e5ecf5}
.stock,.single{fill:#385e93}.current,.direct{fill:#b11a47}.prior{fill:#6b4199}
@media(prefers-color-scheme:dark){
text{fill:#eef5ff}.bg{fill:#151f2d}.sub{fill:#becfe0}.rule{stroke:#394e65}.track{fill:#293b51}
.stock,.single{fill:#a0c6fa}.current,.direct{fill:#ff98b1}.prior{fill:#dab1ff}}
</style>""",
        f'<rect class="bg" width="{w}" height="{h}" rx="12"/>',
    ]

    def label(xx, y, text, pt=size, cls="", *, at="start", bold=False):
        weight = 700 if bold else 400
        parts.append(
            f'<text x="{xx}" y="{y}" fill="currentColor" font-size="{pt}" class="{cls}" '
            f'text-anchor="{at}" font-weight="{weight}">{escape(text)}</text>'
        )

    def rule(y):
        parts.append(f'<path class="rule" d="M {pad} {y} H {right}"/>')

    label(pad, 27, title, 17 if small else 22, bold=True)
    if not small:
        label(right, 27, "50 paired rounds", 15, "sub", at="end", bold=True)
    caption = note + " · shorter is faster"
    if not small:
        caption += " · Astropy 7.2.4 and Rastropy 0.13.0"
    label(pad, 48 if small else 53, caption, 12 if small else 16, "sub")
    first = "Library" if view == STYLE else "Scope" if view == GENERAL else "Call"
    second = "Call" if view == STYLE else "Library"
    for xx, name, anchor in (
        (pad, first, "start"),
        (method, second, "start"),
        (x, "Elapsed", "start"),
        (clock, "Median", "end"),
        (ratio, "Speed", "middle"),
    ):
        label(xx, head - 14, name, size, "sub", at=anchor)
    for i, (task, row) in enumerate(groups.items()):
        y0 = head + i * stride
        parts.append(f'<g id="{task}">')
        rule(y0 - 4)
        name = row["short"]
        count = f"{row['count']} {row['unit']} · {row['calls']} planes"
        if row["calls"] == 1:
            count = "1 file · 1 plane"
        if small:
            count = f"{row['count']} {row['unit']}"
        label(pad, y0 + 19, name, 14 if small else 19, bold=True)
        label(right, y0 + 19, count, size, "sub", at="end")
        maximum = max(row["times"][a] for pair in view for a in pair)
        for j, pair in enumerate(view):
            line = y0 + 45 + j * gap
            key, first, second = labels(pair, view)
            label(pad, line + 10, key, 11 if small else 16, bold=True)
            for k, (a, method_name) in enumerate(zip(pair, (first, second), strict=True)):
                y = line + k * (19 if small else 22)
                time = row["times"][a]
                width = span * time / maximum
                label(method, y, method_name, 11 if small else 16, a, bold=True)
                parts.append(f'<path class="track" d="M {x} {y - 10} H {ax} v 11 H {x} Z"/>')
                parts.append(
                    f'<rect class="{a}" x="{x}" y="{y - 10}" width="{width:.5f}"'
                    ' height="11" rx="2"/>'
                )
                if width < 2:
                    parts.append(f'<circle class="{a}" cx="{x + width:.5f}" cy="{y - 4.5}" r="2"/>')
                label(clock, y, show(time), size, a, at="end")
            score = row["scores"]["-".join(pair)]
            gain = f"{score['paired'][0]:.2f}×" if score["stable"] else "—"
            label(ratio, line + 11, gain, 14 if small else 19, pair[1], at="middle", bold=True)
        parts.append("</g>")
    rule(high - 4)
    foot = "Scale resets per task. A dash means a noisy repeat."
    detail = "Mapping can defer reading the pixels."
    if "m13" in groups:
        detail = "M13 falls back in the specialized scopes."
    if view == STYLE:
        detail = "Below 1× favors opening once."
    if small:
        label(pad, high + 16, foot, 12, "sub")
        label(pad, high + 34, detail, 12, "sub")
    else:
        label(pad, high + 21, foot + " " + detail, 15, "sub")
    parts.append("</svg>")
    result = "\n".join(parts) + "\n"
    require(len(ElementTree.fromstring(result).findall("{*}g")) == len(groups), "row count")
    return result


def build(groups):
    groups = chart_rows(groups)
    for name, (base, title, tasks) in VIEW.items():
        subset = {t: groups[t] for t in tasks}
        for small in (False, True):
            yield (
                HERE / (name + ("-mobile" if small else "") + ".svg"),
                svg(subset, base, small, title),
            )

    html = HERE / "compare.html"
    payload = json.dumps(groups, allow_nan=False, indent=2, ensure_ascii=False).replace(
        "<", r"\u003c"
    )
    text, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        html.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("missing chart data")
    yield html, text


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            if path.read_text() != content:
                raise ValueError(f"stale {path}")
        else:
            path.write_text(content)
