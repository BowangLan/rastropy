"""Two measured elapsed times on one linear scale per task, for GitHub Markdown."""

from html import escape
from xml.etree import ElementTree as XML

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.charts import show


def value(score):
    if not score["stable"]:
        return "—", "Noisy repeat"
    decision = {"Inconclusive": "Uncertain", "Faster": "Faster", "Slower": "Slower"}[
        score["decision"]
    ]
    return f"{score['paired'][0]:.2f}×", decision


def elapsed(
    rows, title, subtitle, small, *, names=("Astropy", "Rastropy"), keys=("stock", "current")
):
    """The two bars are elapsed medians. The number at right uses within-round ratios."""
    w, pad, head, tail = (360, 13, 77, 55) if small else (948, 23, 104, 57)
    x, span, right, mid = (88, 166, 347, 301) if small else (437, 281, 819, 884)
    small_step, big_step = 19, 20

    def height(row):
        return (107 if small else 77) + (small_step if small else big_step) * len(
            row.get("scopes", ())
        )

    total = head + sum(height(r) for r in rows) + tail
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{total}" '
        f'viewBox="0 0 {w} {total}" role="img" font-family="Arial, sans-serif">',
        f"<title>{escape(title)} · {escape(subtitle)}</title>",
        "<desc>Shorter time wins. Compare the two bars on each row. "
        "The multiplier is the median of paired ratios. "
        "A dash means one or both repeat checks failed.</desc>",
        """<style>
text{fill:#152e47;font-variant-numeric:tabular-nums}
.bg{fill:#f8fafd}.sub{fill:#485e76}.rule{stroke:#d2dfe9}.track{fill:#e3ebf4}
.stock{fill:#365f96}.current{fill:#ae1c49}.prior{fill:#71469a}
@media(prefers-color-scheme:dark){
text{fill:#f2f6ff}.bg{fill:#121f2f}.sub{fill:#bbcee4}.rule{stroke:#3a516c}.track{fill:#293c54}
.stock{fill:#a1c6fe}.current{fill:#ff98b8}.prior{fill:#d9baff}}
</style>""",
        f'<rect class="bg" width="{w}" height="{total}" rx="14"/>',
    ]

    def text(x, y, s, size, cls="", weight=500, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" class="{cls}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(s)}</text>'
        )

    def rule(y):
        parts.append(f'<path d="M{pad} {y}H{w - pad}" class="rule"/>')

    text(pad, 30 if small else 37, title, 20 if small else 27, weight=700)
    text(pad, 55 if small else 62, subtitle, 13 if small else 16, "sub")
    if not small:
        text(w - pad, 36, "Astropy 7.2.4 · Rastropy 0.13.0", 15, "sub", anchor="end")
        for pos, desc, anchor in (
            (pad, "Task", "start"),
            (342, "Method", "start"),
            (x, "Median time · shorter is faster", "start"),
            (right, "Elapsed", "end"),
            (mid, "Speed", "middle"),
        ):
            text(pos, 90, desc, 15, "sub", anchor=anchor)

    y = head
    for r in rows:
        scopes = r.get("scopes", ())
        a, b = (r["times"][k] for k in keys)
        require(min(a, b) > 0, "positive times")
        factor, result = value(r["score"])
        parts.append(f'<g id="{escape(r["id"])}">')
        parts.append(f"<title>{escape(r['label'])} · {show(a)} vs. {show(b)} · {factor}</title>")
        rule(y)
        baseline = y + (23 if small else 32)
        text(pad, baseline, r["label"], 14 if small else 17, weight=700)
        text(pad, baseline + (19 if small else 21), r["detail"], 12 if small else 14, "sub")
        for j, scope in enumerate(scopes):
            dy = (small_step if small else big_step) * j
            text(
                pad,
                baseline + (38 if small else 41) + dy,
                scope,
                12 if small else 14,
                "current",
                600,
            )
        offset = 0 if small else (height(r) - 77) // 2
        text(mid, baseline + offset + 2, factor, 18 if small else 21, weight=700, anchor="middle")
        text(mid, baseline + offset + 21, result, 11 if small else 14, "sub", anchor="middle")
        for j, (k, method, time) in enumerate(zip(keys, names, (a, b), strict=True)):
            dy = baseline + (44 + small_step * len(scopes) if small else offset - 1) + j * 24
            width = span * time / max(a, b)
            text(pad if small else 342, dy, method, 13 if small else 16, k, 600)
            parts.append(
                f'<rect x="{x}" y="{dy - 11}" width="{span}" height="12" rx="2" class="track"/>'
            )
            parts.append(
                f'<rect x="{x}" y="{dy - 11}" width="{width:.6f}" height="12" rx="2" class="{k}"/>'
            )
            if width < 3:
                parts.append(f'<circle cx="{x + width:.6f}" cy="{dy - 5}" r="2.5" class="{k}"/>')
            text(right, dy, show(time), 13 if small else 15, k, 600, "end")
        parts.append("</g>")
        y += height(r)
    rule(y)
    text(
        pad,
        y + 20,
        "Shorter is faster · one scale per row"
        if small
        else "Each task uses its own time scale. Speedups use paired runs.",
        12 if small else 15,
        "sub",
    )
    text(
        pad,
        y + 40,
        "A dash means a repeat check failed."
        if small
        else "A dash means a repeat check failed. A dot marks a very short bar.",
        12 if small else 15,
        "sub",
    )
    parts.append("</svg>")
    svg = "\n".join(parts) + "\n"
    root = XML.fromstring(svg)
    require([g.attrib["id"] for g in root.findall("{*}g")] == [r["id"] for r in rows], "chart IDs")
    return svg
