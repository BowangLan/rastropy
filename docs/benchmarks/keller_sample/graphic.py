"""Two scales for the same subjects. Minutes to finish, then stars reached in fixed time."""

from html import escape

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.keller_sample.analysis import HOURS
from docs.benchmarks.keller_sample.report import NAMES


def display(score):
    center = score["ratio"][0]
    if score["decision"] == "Faster":
        return f"{center:.2f}× faster"
    if score["decision"] == "Slower":
        return f"{100 * (1 / center - 1):.1f}% more time"
    if score["decision"] == "Withheld":
        return "Ratio withheld"
    return "No clear gain"


def graphic(summary, small=False):
    w, h = (382, 640) if small else (960, 514)
    pad = 17 if small else 32
    right = w - pad
    timings = summary["costs"]["cpu"]
    seconds = timings["seconds"]
    speed = display(timings["sum"])
    require(len(summary["systems"]) == 33, "sample")
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" '
        'font-family="Arial,Helvetica,sans-serif" aria-labelledby="title desc">',
        "<title id='title'>Searching 33 known binaries with Astropy and Rastropy</title>",
        "<desc id='desc'>CPU time for both full period grids. "
        f"Astropy {seconds['stock'] / 60:.1f} min, Rastropy {seconds['rust'] / 60:.1f} min. "
        "Each strip shows the same 33 targets in order. A dot marks a direct match. "
        "A solid block marks another completed search. Gray indicates an unsearched star.</desc>",
        """<style>
.bg{fill:#f6f8fc}.ink{fill:#142438}.sub{fill:#4b627c}
.stock{fill:#345d96}.rust{fill:#b52153}.off{fill:#d7e0ec}
.pale{opacity:.44}.dot{fill:#fff}.rule{stroke:#d1dbe8}
@media(prefers-color-scheme:dark){
.bg{fill:#141f2c}.ink{fill:#f4f8ff}.sub{fill:#b5c3d7}.stock{fill:#97c1ff}
.rust{fill:#ff8caa}.off{fill:#303f52}.dot{fill:#142438}.rule{stroke:#384a60}}
</style>""",
        f'<rect class="bg" width="{w}" height="{h}" rx="16"/>',
    ]

    def label(x, y, text, size=15, color="ink", weight=500, align="start"):
        lines.append(
            f'<text x="{x}" y="{y}" font-size="{size}" class="{color}" '
            f'font-weight="{weight}" text-anchor="{align}">{escape(text)}</text>'
        )

    def rule(y):
        lines.append(f'<path d="M{pad} {y}H{right}" class="rule"/>')

    label(pad, 31 if small else 40, "33 eclipsing binaries", 22 if small else 27, weight=700)
    label(right, 30 if small else 40, speed, 14 if small else 22, "rust", 700, "end")
    label(
        pad,
        55 if small else 67,
        "CPU time for both grids · shorter is faster"
        if small
        else "CPU time to search all 428,950,215 trial periods · shorter is faster",
        14 if small else 17,
        "sub",
    )
    arms = ("stock", "rust")
    start = 100 if small else 157
    limit = right - (93 if small else 137)
    for j, arm in enumerate(arms):
        y = (83 if small else 101) + j * (32 if small else 38)
        label(pad, y + 5, NAMES[arm], 14 if small else 17, arm, 700)
        length = seconds[arm] / max(seconds[k] for k in arms) * (limit - start)
        lines.append(
            f'<rect id="time-{arm}" x="{start}" y="{y - 8}" class="{arm}" '
            f'width="{length:.6f}" height="16" rx="3"/>'
        )
        label(right, y + 5, f"{seconds[arm] / 60:.1f} min", 14 if small else 18, arm, 700, "end")
    rule(145 if small else 172)
    y = 174 if small else 208
    label(pad, y, "How far does one CPU get?", 19 if small else 22, weight=700)
    label(
        pad,
        y + 21 if small else y + 25,
        "Each block is one star, always in the same order."
        if small
        else "One block per star. A dot marks a first peak within one frequency step.",
        13 if small else 16,
        "sub",
    )
    if not small:
        for x, value, anchor in (
            (pad, "Budget", "start"),
            (140, "Method", "start"),
            (277, "Search order", "start"),
            (798, "Searched", "end"),
            (right, "Matched", "end"),
        ):
            label(x, 268, value, 14, "sub", 600, anchor)
    for hi, hours in enumerate(HOURS):
        y0 = (221 if small else 282) + hi * (117 if small else 65)
        rule(y0 - 5)
        label(pad, y0 + (16 if small else 30), f"{hours} h", 15 if small else 17, weight=700)
        if small:
            label(right, y0 + 16, "Searched  /  matched", 12, "sub", 500, "end")
        x = pad if small else 277
        pitch = ((right if small else 681) - x) / 33
        for j, arm in enumerate(arms):
            row = summary["budgets"][str(hours)][arm]
            n = row["hits"]["n"]
            matched = row["hits"]["direct"]
            y = y0 + (34 + 42 * j if small else 14 + 26 * j)
            label(pad if small else 140, y + 4, NAMES[arm], 13 if small else 15, arm, 700)
            if small:
                label(right, y + 4, f"{n}  /  {matched}", 14, arm, 700, "end")
                y += 16
            else:
                label(798, y + 4, str(n), 16, arm, 700, "end")
                label(right, y + 4, str(matched), 16, arm, 700, "end")
            lines.append(f'<g id="budget-{hours}-{arm}">')
            for pos, idx in enumerate(summary["order"]):
                star = summary["systems"][idx]
                hit = star["labels"][star["ref"]]["direct"]
                c = "off" if pos >= n else (arm if hit else f"{arm} pale")
                a = x + pitch * pos
                lines.append(
                    f'<rect x="{a:.3f}" y="{y - 7}" width="{pitch - 1.6:.3f}" height="14" '
                    f'rx="2" class="{c}"><title>{escape(star["name"])}</title></rect>'
                )
                if pos < n and hit:
                    lines.append(
                        f'<circle class="dot" cx="{a + (pitch - 1.6) / 2:.3f}" cy="{y}" r="2.2"/>'
                    )
            lines.append("</g>")
    if small:
        label(pad, 587, "Dot = period match. Gray = unsearched.", 13, "sub")
        label(pad, 609, "First peak within one step. No cuts.", 13, "sub")
        label(pad, 627, "Times and counts use the primary runs.", 12, "sub")
    else:
        label(
            pad,
            495,
            "Gray = unsearched. Match within one frequency step, before cuts. Primary runs only.",
            15,
            "sub",
        )
    return "\n".join(lines + ["</svg>", ""])
