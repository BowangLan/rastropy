"""Show times in familiar units and compare paired speedups on one logarithmic scale."""

from html import escape
from math import log10

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.gaussian_pruning.report import LABELS, OBSERVED, scale


def speed(r):
    if r["decision"] != "Faster":
        return "Withheld" if r["decision"] == "Withheld" else "Unclear"
    return f"{r['ratio'][0]:,.2f}×"


def plot(rows, small=False):
    """Use hollow markers for earlier Rust so identical ratios remain visible."""
    w, h, pad = (394, 1179, 18) if small else (1000, 820, 30)
    start, end = (28, w - 28) if small else (608, 861)
    right = w - pad
    buf = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        'role="img" aria-labelledby="title desc" font-family="Arial,Helvetica,sans-serif">',
        '<title id="title">Gaussian Bayesian Blocks with Astropy and Rastropy</title>',
        '<desc id="desc">CPU time including input, processing and ECSV output. '
        "Circles show the speed of each Rust implementation relative to Astropy. "
        "Each step to the right is a tenfold speed increase. "
        + " ".join(
            escape(f"{r['title']}, {r['subtitle']}. {speed(r['clocks']['cpu']['current'])}.")
            for r in rows.values()
        )
        + "</desc>",
        """<style>
.bg{fill:#f7f9fc}.ink{fill:#15283f}.sub{fill:#50647c}.stock{fill:#305e98}
.rust{fill:#af214f}.line{stroke:#d5deea}.earlier{fill:#476474}
.trail{stroke:#93a7b7;stroke-width:2.5}.ring{fill:none;stroke:#476474;stroke-width:2}
.new{fill:#b52153;stroke:#f7f9fc;stroke-width:1.2}.axis{stroke:#bbcadc;stroke-dasharray:3 4}
@media (prefers-color-scheme:dark){
.bg{fill:#132030}.ink{fill:#f4f8fc}.sub{fill:#b7c6d9}.stock{fill:#94c4ff}
.rust{fill:#ff96b4}.line{stroke:#304458}.earlier{fill:#adc4ce}
.trail{stroke:#7c96ab}.ring{stroke:#adc4ce}.new{fill:#ff96b4;stroke:#132030}
.axis{stroke:#3e5166}}
</style>""",
        f'<rect class="bg" width="{w}" height="{h}" rx="15"/>',
    ]

    def label(x, y, value, size=14, color="ink", bold=500, align="start"):
        buf.append(
            f'<text x="{x}" y="{y}" font-size="{size}" class="{color}" '
            f'font-weight="{bold}" text-anchor="{align}">{escape(value)}</text>'
        )

    def dot(x, y, earlier=False, name=""):
        kind, radius = ("ring", 8) if earlier else ("new", 5.2)
        buf.append(f'<circle cx="{x:.5f}" cy="{y}" r="{radius}" class="{kind}">{name}</circle>')

    def line(x1, x2, y):
        buf.append(f'<path d="M{x1} {y}H{x2}" class="line"/>')

    def axis(y):
        for i, value in enumerate(("1×", "10×", "100×", "1,000×")):
            x = start + (end - start) * i / 3
            anchor = "middle" if i in (1, 2) else ("start" if i == 0 else "end")
            label(x, y, value, 12 if small else 14, "sub", 600, anchor)
            if not small:
                buf.append(f'<path d="M{x} {y + 12}v258" class="axis"/>')

    def point_pair(y, a):
        buf.append(f'<path d="M{start} {y}H{end}" class="line"/>')
        if small:
            for i in range(4):
                x = start + i * (end - start) / 3
                buf.append(f'<path d="M{x} {y - 5}v10" class="line"/>')
        points = {}
        for key in ("earlier", "current"):
            if a[key]["decision"] == "Faster":
                val = a[key]["ratio"][0]
                require(1 <= val <= 1000, "speedup axis domain")
                points[key] = start + log10(val) * (end - start) / 3
        if len(points) == 2:
            buf.append(f'<path d="M{points["earlier"]} {y}H{points["current"]}" class="trail"/>')
        for key, x in points.items():
            marker = f"<title>{key.capitalize()} {speed(a[key])}</title>"
            dot(x, y, key == "earlier", marker)

    label(pad, 35 if small else 43, "Gaussian Bayesian Blocks", 23 if small else 29, bold=700)
    label(
        pad,
        59 if small else 70,
        "CPU time for input, fitting and saved output"
        if small
        else "CPU time including input and saved output · 12 paired rounds on one core",
        14 if small else 17,
        "sub",
    )
    ly = 86 if small else 97
    if small:
        label(pad, ly + 5, "Astropy", 14, "stock", 700)
        dot(128, ly, True)
        label(145, ly + 5, "Earlier Rust", 14, "earlier", 700)
        dot(right - 81, ly)
        label(right, ly + 5, "Rastropy", 14, "rust", 700, "end")
        label(pad, 117, "Speed vs. Astropy · each step is 10× faster", 14, "sub")
    else:
        dot(pad + 9, ly, True)
        label(pad + 25, ly + 5, "Earlier Rust", 16, "earlier", 700)
        dot(pad + 170, ly)
        label(pad + 182, ly + 5, "Rastropy", 16, "rust", 700)
        label(353, 102, "Speed vs. Astropy · each step to the right is 10× faster", 16, "sub")
    line(pad, right, 134 if small else 121)
    for group, caption in enumerate(("Kepler observations", "Simulations")):
        y = (164 + group * 477) if small else (155 + group * 311)
        label(pad, y, caption, 18 if small else 20, bold=700)
        if small:
            axis(y + 25)
        else:
            for x, text, color in (
                (344, "Astropy", "stock"),
                (458, "Earlier Rust", "earlier"),
                (572, "Rastropy", "rust"),
                (right, "Speedup", "sub"),
            ):
                label(x, y, text, 15, color, 700, "end")
            axis(y)
        selected = [k for k in LABELS if (k in OBSERVED) is (group == 0)]
        for index, name in enumerate(selected):
            d = rows[name]
            stats = d["clocks"]["cpu"]
            t = stats["current"]["median"]
            old = scale(stats["earlier"]["median"]["reverse"])
            now, ref = scale(t["rust"]), scale(t["stock"])
            mid = y + (52 + index * 85 if small else 37 + index * 54)
            title = d["title"]
            buf.append(f'<g id="{name}">')
            if small:
                label(pad, mid, title, 15, "ink", 700)
                label(pad, mid + 17, d["subtitle"], 12, "sub")
                label(pad, mid + 37, ref, 14, "stock", 700)
                label(145, mid + 37, old, 14, "earlier", 600)
                label(right, mid + 37, now, 14, "rust", 700, "end")
                point_pair(mid + 55, stats)
            else:
                label(pad, mid - 3, title, 16, "ink", 700)
                label(pad, mid + 15, d["subtitle"], 13, "sub")
                label(344, mid + 5, ref, 15, "stock", 600, "end")
                label(458, mid + 5, old, 15, "earlier", 600, "end")
                label(572, mid + 5, now, 15, "rust", 700, "end")
                point_pair(mid, stats)
            label(
                right,
                mid if small else mid + 5,
                speed(stats["current"]),
                16 if small else 18,
                "rust",
                700,
                "end",
            )
            buf.append("</g>")
    if small:
        line(pad, right, 1107)
        label(pad, 1134, "Astropy", 14, "stock", 700)
        label(145, 1134, "Earlier Rust", 14, "earlier", 700)
        label(right, 1134, "Rastropy", 14, "rust", 700, "end")
        label(pad, 1159, "Times are medians. Dots use paired ratios.", 13, "sub")
    else:
        line(pad, right, 763)
        label(
            pad,
            795,
            "Dots show median paired speedups. Times are medians per complete job.",
            15,
            "sub",
        )
    return "\n".join(buf + ["</svg>", ""])
