"""Time, matched ratios and signal recovery on the original sparse survey."""

from html import escape
from math import log10

from docs.benchmarks.development275.schedule import require

THEME = """
.bg{fill:#f7f9fc}.ink{fill:#122942}.sub{fill:#4a6179}.stock{fill:#285797}.rust{fill:#b11e4a}
.line{stroke:#d4dfeb}.stem{stroke:#839caf;stroke-width:3}
.track{fill:#dfe8ed}.hit{fill:#087664}.point{stroke:#f7f9fc;stroke-width:1.7}
@media(prefers-color-scheme:dark){
.bg{fill:#112135}.ink{fill:#f4f8fc}.sub{fill:#bacddd}.stock{fill:#88c9ff}.rust{fill:#ff92af}
.line{stroke:#304558}.stem{stroke:#8197ad}.track{fill:#2a4058}.hit{fill:#55dbc0}
.point{stroke:#112135}}
"""


def seconds(t):
    if t >= 60:
        m, s = divmod(round(t), 60)
        return f"{m:d} min {s:02d} s"
    if t >= 1:
        return f"{t:.2f} s"
    return f"{1000 * t:.1f} ms"


def benefit(pair):
    if pair["decision"] == "Withheld":
        return "Withheld"
    if pair["decision"] == "Inconclusive":
        return "Unclear"
    return f"{pair['ratio'][0]:.2f}×"


def plot(data, small=False):
    width, height, pad = (402, 814, 19) if small else (1000, 558, 30)
    end = width - pad
    chart_min, chart_max = (40, 360) if small else (173, 778)
    title = "How long does screening take?"
    rows = [v["groups"]["all"] for v in data.values()]
    require(len(rows) == 3, "three populations")
    desc = " ".join(
        f"{r['size']:,} curves, Astropy {seconds(r['seconds']['stock']['wall'])}, "
        f"Rastropy {seconds(r['seconds']['rust']['wall'])}. "
        f"{benefit(r['pairs']['current']['wall'])}."
        for r in rows
    )
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'role="img" aria-labelledby="title desc" font-family="Arial,Helvetica,sans-serif">',
        f'<title id="title">{title}</title><desc id="desc">{desc}</desc>',
        f'<style>{THEME}</style><rect class="bg" width="{width}" height="{height}" rx="14"/>',
    ]

    def text(x, y, label, size=16, color="ink", weight=400, anchor="start"):
        out.append(
            f'<text x="{x}" y="{y}" class="{color}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(label)}</text>'
        )

    def timing(x):
        require(0.1 <= x <= 10000, "wall clock range")
        return chart_min + (chart_max - chart_min) * (log10(x) + 1) / 5

    def line(x1, y1, x2, y2, cls="line"):
        out.append(f'<path class="{cls}" d="M{x1} {y1} L{x2} {y2}"/>')

    text(pad, 39, title, 23 if small else 28, weight=700)
    text(pad, 66, "8–22 visits per simulated source · One CPU", 15 if small else 18, "sub")
    for x, color, label in [
        (pad, "rust", "Rastropy"),
        (pad + 145, "stock", "Astropy"),
    ]:
        out.append(f'<circle cx="{x + 7}" cy="92" r="6" class="{color}"/>')
        text(x + 21, 98, label, 17, color, 700)
    if not small:
        text(end, 97, "Each step takes 10× longer", 16, "sub", anchor="end")
        text(pad, 135, "Sources", 15, "sub", 700)
        text(end, 135, "Paired speedup", 15, "sub", 700, "end")
    else:
        text(pad, 125, "Each step takes 10× longer", 15, "sub")
    baseline = 156 if small else 135
    for value, label in zip(
        (0.1, 1, 10, 100, 1000, 10000),
        ("0.1 s", "1 s", "10 s", "100 s", "1k s", "10k s"),
        strict=True,
    ):
        x = timing(value)
        text(x, baseline, label, 14, "sub", anchor="middle")
        if not small:
            line(x, 146, x, 344)
    for i, r in enumerate(rows):
        y = 243 + i * 111 if small else 195 + i * 67
        pair = r["pairs"]["current"]["wall"]
        text(
            pad,
            y - (54 if small else 6),
            f"{r['size']:,}" + (" sources" if small else ""),
            17 if small else 19,
            weight=700,
        )
        text(end, y - (54 if small else 10), benefit(pair), 18 if small else 22, "rust", 700, "end")
        if not small and pair["decision"] != "Withheld":
            _, low, high = pair["ratio"]
            text(end, y + 10, f"{low:.1f}–{high:.1f}×", 14, "sub", anchor="end")
        if small:
            line(chart_min, y, chart_max, y)
            for j in range(6):
                x = timing(10 ** (j - 1))
                line(x, y - 7, x, y + 7)
        times = {k: r["seconds"][k]["wall"] for k in ("rust", "stock")}
        line(timing(times["rust"]), y, timing(times["stock"]), y, "stem")
        for name, elapsed in times.items():
            x = timing(elapsed)
            pos = max(pad + 48, min(end - 50, x))
            text(pos, y - 15, seconds(elapsed), 15 if small else 17, name, 700, "middle")
            out.append(
                f'<circle class="{name} point" data-seconds="{elapsed}" cx="{x}" cy="{y}" r="7"/>'
            )
    if small:
        text(pad, 509, "Dots show total elapsed time. Speedups", 15, "sub")
        text(pad, 529, "use the median of paired rounds.", 15, "sub")
    else:
        text(
            pad,
            376,
            "Dots show wall totals. Speedups show paired medians and 95% intervals.",
            16,
            "sub",
        )
    y = 551 if small else 396
    line(pad, y, end, y)
    text(pad, y + 36, "Both found the same signals", 22, weight=700)
    sub = "Recovery at 4× the median visit error"
    text(pad, y + 61, sub if small else sub + " · 100,000 injections of each type", 15, "sub")
    counts = rows[-1]["counts"]
    for i, label in enumerate(("1-visit flash", "3-visit plateau", "2-visit dip")):
        k = 3 + 5 * i
        n = counts["n"][k]
        require(n == 100_000, "equal comparison")
        hit = counts["hit"][k]
        x = pad if small else pad + i * 322
        length = (end - x) if small else 291
        top = y + 93 + (51 * i if small else 0)
        text(x, top, label, 16, weight=700)
        text(x + length, top, f"{hit / n:.1%}", 17, "hit", 700, "end")
        for fraction, cls in [(1, "track"), (hit / n, "hit")]:
            out.append(
                f'<rect class="{cls}" x="{x}" y="{top + 9}" width="{length * fraction}" '
                'height="9" rx="4"/>'
            )
    text(
        pad,
        height - 17,
        "100,000 injections of each type"
        if small
        else "Both flagged 1,537 of 500,000 noise-only curves. The cadence came from one galaxy.",
        15,
        "sub",
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"
