"""Separate effects of the scoring rule from the cost of evaluating that same rule."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure

METHODS = (
    ("stock", "Astropy", "stock"),
    ("preview", "Earlier Rust", "fill"),
    ("rust", "Rastropy", "rust"),
)
SCORES = (("likelihood", "Likelihood", "hit"), ("snr", "Depth SNR", "change"))


def claim(s):
    decision = s["decision"]
    if decision == "Withheld":
        return "Unstable repeats"
    if decision == "Inconclusive":
        return "Inconclusive"
    ratio = s["ratio"][0]
    require(
        (decision == "Faster" and ratio > 1) or (decision == "Slower" and ratio < 1), "direction"
    )
    if decision == "Faster":
        return f"{ratio:.2f}× faster"
    return f"{1 / ratio:.2f}× slower"


def timing(stats, *, mobile=False, score="Depth SNR", weighted=False):
    """Only label speedups for estimates that qualify under the registered controls."""
    w, h, x = (410, 502, 19) if mobile else (974, 406, 30)
    clock = stats["cpu"]
    totals = clock["seconds"]
    scores = clock["sum"]["scores"]
    length = max(totals[k] for k, _, _ in METHODS)
    right = w - x
    title = "Searching 33 ZTF binaries"
    subtitle = ("Reported errors" if weighted else "Equal weights") + "  ·  " + score
    alt = (
        subtitle
        + ". Total CPU minutes. "
        + ", ".join(f"{name} {totals[key] / 60:.2f}" for key, name, _ in METHODS)
        + "."
    )
    f = Figure(w, h, title, alt)
    f.text(x, 37 if mobile else 44, title, 22 if mobile else 29, 730)
    f.text(x, 65 if mobile else 75, subtitle, 15 if mobile else 18, 490, "muted")
    if not mobile:
        f.text(right, 43, "428,950,215 trial periods", 18, 660, "muted", "end")
    f.line(x, 85 if mobile else 97, right, 85 if mobile else 97)
    for i, (key, name, style) in enumerate(METHODS):
        y = 117 + i * 76 if mobile else 143 + i * 55
        f.text(x, y, name, 17 if mobile else 19, 680, style)
        f.text(right, y, f"{totals[key] / 60:.2f} min", 17 if mobile else 19, 700, "ink", "end")
        start = x if mobile else 210
        width = right - start - (0 if mobile else 173)
        top = y + 11 if mobile else y - 19
        f.bar(start, top, width, 21, "track", 4)
        f.bar(start, top, width * totals[key] / length, 21, style, 4)
    f.line(x, h - 164 if mobile else h - 119, right, h - 164 if mobile else h - 119)
    for j, (key, label) in enumerate((("stock", "vs. Astropy"), ("preview", "vs. earlier Rust"))):
        xx = x if mobile else x + j * 465
        y = h - 129 + 35 * j if mobile else h - 79
        f.text(xx, y, label if mobile else "Rastropy " + label, 15 if mobile else 17, 560, "ink")
        f.text(
            right if mobile else xx + 432,
            y,
            claim(scores[key]),
            16 if mobile else 19,
            710,
            "rust",
            "end",
        )
    if mobile:
        f.text(x, h - 51, "CPU minutes for the same 428,950,215 periods.", 14, 520, "muted")
        f.text(x, h - 26, "Both bands, including reading and preparation.", 14, 520, "muted")
    else:
        f.text(
            x,
            h - 30,
            "Total CPU minutes for both bands, including reading the data and preparing the grids.",
            17,
            490,
            "muted",
        )
    return f.svg()


def recovery(stats, *, mobile=False):
    """The unit of analysis is a position, even when it failed the variability cut."""
    data = stats["field"]
    primary = data["depth4"]["all"]["counts"]
    w, h, x = (410, 820, 20) if mobile else (974, 641, 30)
    right = w - x
    desc = (
        "Recovered injections out of 64 Gaia positions. "
        f"At four times the reference depth scale, likelihood recovered {primary['likelihood']} "
        f"and depth SNR recovered {primary['snr']}. "
        f"{primary['retained']} with both, {primary['gained']} only with SNR, "
        f"{primary['lost']} only with likelihood."
    )
    title = "Which eclipses did we recover?"
    f = Figure(w, h, title, desc)
    f.text(x, 36 if mobile else 45, title, 19 if mobile else 29, 730)
    f.text(
        x,
        64 if mobile else 76,
        "64 Gaia positions  ·  ZTF observations",
        15 if mobile else 18,
        500,
        "muted",
    )
    for j, (_, label, style) in enumerate(SCORES):
        x0 = x + j * (161 if mobile else 205)
        yy = 95 if mobile else 111
        f.bar(x0, yy - 12, 17, 13, style, 3)
        f.text(x0 + 25, yy, label, 15 if mobile else 18, 630)

    def draw(y, label, key):
        row = data[key]["all"]["counts"]
        require(row["n"] == 64, "fixed denominator")
        f.text(x, y, label, 15 if mobile else 18, 720 if key == "depth4" else 530)
        start = x if mobile else 302
        width = right - start - (48 if mobile else 73)
        for i, (k, _, style) in enumerate(SCORES):
            yy = y + 9 + 20 * i if mobile else y - 24 + 23 * i
            total = row[k]
            f.bar(start, yy, width, 14, "track", 3)
            if total:
                f.bar(start, yy, width * total / 64, 14, style, 3)
            f.text(right, yy + 13, total, 15 if mobile else 17, 680, style, "end")

    for i, (label, case) in enumerate(
        (
            ("2× depth", "depth2"),
            ("4× depth", "depth4"),
            ("8× depth", "depth8"),
            ("4× with a detection limit", "limit4"),
        )
    ):
        draw((130 + 78 * i) if mobile else (162 + 57 * i), label, case)
    a = primary
    yy = 449 if mobile else 392
    f.text(x, yy, "At 4× depth", 17 if mobile else 19, 690)
    if mobile:
        f.text(
            x,
            yy + 27,
            f"{a['retained']} both   ·   {a['gained']} SNR only   ·   {a['lost']} likelihood only",
            15,
            540,
        )
        f.text(x, yy + 53, "First peak within one frequency step, passing cuts.", 13, 490, "muted")
    else:
        f.text(
            x + 191,
            yy,
            f"{a['retained']} both    ·    {a['gained']} SNR only    ·    "
            f"{a['lost']} likelihood only    ·    {a['missed']} neither",
            18,
            550,
        )
        f.text(
            x,
            yy + 33,
            "A recovery needs the first peak within one frequency step and all post-search cuts.",
            16,
            480,
            "muted",
        )
    f.line(x, 526 if mobile else 447, right, 526 if mobile else 447)
    f.text(
        x, 560 if mobile else 482, "Leads to review without injections", 17 if mobile else 21, 690
    )
    draw(594 if mobile else 528, "Unaltered photometry", "observed")
    draw(673 if mobile else 584, "Shuffled photometry", "shuffled")
    if mobile:
        f.text(x, 764, "All bars show counts out of 64. Leads have", 14, 480, "muted")
        f.text(x, 788, "unknown truth. Each score refits every trial.", 14, 480, "muted")
    else:
        f.text(
            x,
            h - 20,
            "Each bar spans 0–64. A lead warrants inspection. Its true status is unknown.",
            16,
            480,
            "muted",
        )
    return f.svg()
