"""Show paired outcomes at equal and inverse-variance weights for each binary."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.weighted_bls import analysis as a


def result(fit):
    if fit["direct"]:
        return "Match", "hit"
    if fit["closest_steps"] <= 1:
        return "Tie", "change"
    return "Miss", "muted"


def matrix(stars, mobile):
    sample = [r for r in stars if r["primary"]]
    require(len(sample) == 15 and len({r["name"] for r in sample}) == 15, "in-range systems")
    keys = [k for s in a.SCORES for k in a.pair(s)]
    totals = [sum(r[k]["direct"] for r in sample) for k in keys]
    title = "Which periods still match?"
    alt = (
        f"First-peak matches among 15 known binaries. Likelihood falls from {totals[0]} "
        f"to {totals[1]} with reported errors. Depth SNR falls from {totals[2]} "
        f"to {totals[3]}. Later ties do not count."
    )
    w, h, x = (410, 713, 15) if mobile else (974, 829, 30)
    f = Figure(w, h, title, alt)
    f.text(x, 36 if mobile else 46, title, 21 if mobile else 29, 730)
    subtitle = "First maximum within one frequency step"
    if not mobile:
        subtitle += " of the published value, before any cuts"
    f.text(x, 62 if mobile else 77, subtitle, 14 if mobile else 18, 460, "muted")
    centers = (157, 222, 305, 370) if mobile else (303, 477, 690, 864)
    span = 60 if mobile else 162
    top = 100 if mobile else 120
    for j, score in enumerate(a.SCORES):
        left, right = centers[2 * j : 2 * j + 2]
        f.text((left + right) / 2, top, a.LABELS[score], 15 if mobile else 20, 690, "ink", "middle")
        f.line(left - span / 2, top + 10, right + span / 2, top + 10)
    header = top + (33 if mobile else 40)
    f.text(x, header, "Binary", 13 if mobile else 17, 600, "muted")
    for j, cx in enumerate(centers):
        name = ("Equal", "Errors")[j % 2] if mobile else a.NAMES[j % 2]
        f.text(cx, header, name, 13 if mobile else 17, 570, "muted", "middle")
    f.line(x, header + 12, w - x, header + 12)
    step = 29 if mobile else 34
    first = header + (33 if mobile else 39)
    for i, row in enumerate(sample):
        cy = first + i * step
        f.text(x, cy, row["name"], 14 if mobile else 17, 570)
        for k, cx in zip(keys, centers, strict=True):
            word, style = result(row[k])
            if style != "muted":
                f.bar(cx - span / 2, cy - (17 if mobile else 20), span, step - 5, style, 5)
            f.text(
                cx,
                cy,
                word,
                13 if mobile else 16,
                650 if style != "muted" else 460,
                "light" if style != "muted" else "muted",
                "middle",
            )
    y = first + 15 * step + (7 if mobile else 10)
    f.line(x, y - step + 10, w - x, y - step + 10)
    f.text(x, y, "Matches", 15 if mobile else 19, 690)
    for count, cx in zip(totals, centers, strict=True):
        f.text(cx, y, f"{count}/15", 15 if mobile else 19, 730, "hit", "middle")
    if mobile:
        f.text(x, h - 60, "Equal gives each observation the same weight.", 14, 500, "muted")
        f.text(x, h - 38, "Errors gives more weight to more precise points.", 14, 500, "muted")
        f.text(x, h - 16, "Tie means only a later equal peak matched.", 14, 500, "muted")
    else:
        f.text(
            x,
            h - 59,
            "Reported errors give more weight to measurements with smaller quoted uncertainties.",
            17,
            500,
            "muted",
        )
        f.text(
            x,
            h - 29,
            "Tie means a later peak with the same power matched. Only the first maximum counts.",
            17,
            500,
            "muted",
        )
    return f.svg()
