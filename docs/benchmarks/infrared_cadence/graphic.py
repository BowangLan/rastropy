"""Separate CPU comparisons and calendar-weighted recovery. All lengths start at zero."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.infrared_cadence import search
from docs.benchmarks.infrared_controls.graphic import decision, duration


def errors(summary, matched, mobile=False):
    """Equal-width axes show descriptive changes under the same count distribution."""
    raw = [
        g["rows"][search.DURATION]["effects"][search.PRIMARY]["recovered"]
        for g in summary["groups"][-2:]
    ]
    common = [r["recovered"] for r in matched["groups"]]
    low, high = (g["rows"][search.DURATION]["visits"] for g in summary["groups"][-2:])
    shared = matched["shared"]
    title = "How much does the visit count matter?"
    desc = (
        f"Recovery in lower and higher error groups was {raw[0]:.2%} and {raw[1]:.2%}. "
        f"With a common distribution of visit counts it was {common[0]:.2%} and {common[1]:.2%}."
    )
    width, height, x = (410, 628, 18) if mobile else (964, 496, 29)
    end = width - x
    f = Figure(width, height, title, desc)
    if mobile:
        f.text(x, 36, "How much does the visit", 23, 720)
        f.text(x, 64, "count matter?", 23, 720)
        f.text(x, 94, "One year  ·  +50% flux  ·  Recovery", 15, 530, "muted")
        f.text(x, 118, "Exploratory comparison  ·  0–100% scale", 15, 530, "muted")
        a, b = x, end
    else:
        f.text(x, 46, title, 29, 720)
        f.text(
            x,
            80,
            "Exploratory  ·  One year at +50% flux  ·  Recovery across all dates on a 0–100% scale",
            17,
            530,
            "muted",
        )
        a, b = x + 165, end - 119
    labels = ["Lower errors", "Higher errors"]
    for i, (name, values) in enumerate((("Original groups", raw), ("Same visit mix", common))):
        y = 162 + 169 * i if mobile else 127 + 132 * i
        gap = 100 * (values[0] - values[1])
        f.text(x, y, name, 17 if mobile else 20, 720)
        f.text(
            end,
            y,
            f"Gap {gap:+.2f} pp".replace("-", "−"),
            15 if mobile else 19,
            680,
            "ink",
            "end",
        )
        for j, value in enumerate(values):
            color = ("hit", "change")[j]
            pos = y + (30 + 58 * j if mobile else 40 + 39 * j)
            f.text(x, pos, labels[j], 16 if mobile else 18, 650, color)
            mid = pos + (13 if mobile else -14)
            f.bar(a, mid, b - a, 13 if mobile else 17, "track")
            f.bar(a, mid, (b - a) * value, 13 if mobile else 17, color)
            f.text(end, pos, f"{value:.2%}", 16 if mobile else 19, 710, color, "end")
    if mobile:
        f.line(x, 468, end, 468)
        f.text(x, 497, f"The median was {low:g} visits for lower errors", 15, 500)
        f.text(x, 519, f"and {high:g} for higher errors. Both groups", 15, 500)
        f.text(x, 541, f"shared only {shared} exact visit counts.", 15, 500)
        f.text(x, 580, "Gaps are in percentage points. Visit dates", 14, 520, "muted")
        f.text(x, 602, "and source properties can still differ.", 14, 520, "muted")
    else:
        f.line(x, 370, end, 370)
        f.text(
            x,
            405,
            f"Median visits per source fell from {low:g} in the lower-error group to "
            f"{high:g} in the higher-error group.",
        )
        f.text(
            x,
            433,
            f"Only sources with one of the {shared} shared counts contribute after reweighting.",
        )
        f.text(
            x,
            467,
            "Gaps are in percentage points. Different dates or source properties may still matter.",
            15,
            540,
            "muted",
        )
    return f.svg()


def calendar(summary, mobile=False):
    rows = summary["groups"][0]["rows"]
    title = "How often would WISE catch a flare?"
    description = "A 50% increase in both bands at a uniformly chosen start time. " + " ".join(
        f"{r['days']} days, {r['eligible']:.2%} eligible and "
        f"{r['effects'][search.PRIMARY]['recovered']:.2%} recovered."
        for r in rows
    )
    width, height, x = (410, 686, 18) if mobile else (964, 505, 29)
    end = width - x
    f = Figure(width, height, title, description)
    n = summary["sources"]
    if mobile:
        f.text(x, 33, "How often would WISE", 23, 720)
        f.text(x, 61, "catch a flare?", 23, 720)
        f.text(x, 91, f"{n} sources  ·  +50% flux in both bands", 15, 520, "muted")
        f.text(x, 116, "Share of all possible start dates", 15, 520, "muted")
        a, b, cap = x, end, 154
    else:
        f.text(x, 46, title, 29, 720)
        f.text(
            x,
            81,
            f"{n} field sources  ·  +50% flux in W1 and W2  ·  Share of all possible start dates",
            17,
            500,
            "muted",
        )
        a, b, cap = x + 135, end - 281, 121
    ceiling = 0.30
    f.text(x, cap, "Duration", 14, 650, "muted")
    second = end - (134 if mobile else 148)
    f.text(second, cap, "Eligible", 14, 730, "fill", "end")
    f.text(end, cap, "Recovered", 14, 730, "hit", "end")
    if not mobile:
        for j in range(4):
            u = a + (b - a) * j / 3
            f.text(u, cap, f"{j * 10}%", 13, 540, "muted", "middle")
            f.line(u, cap + 10, u, cap + 298)
    for i, row in enumerate(rows):
        y = cap + (31 + 60 * i if mobile else 38 + 41 * i)
        middle = y + (21 if mobile else -6)
        level = row["effects"][search.PRIMARY]
        p, e = level["recovered"], row["eligible"]
        require(0 <= p <= e <= ceiling, "calendar scale")
        f.text(x, y, f"{row['days']} days", 16, 700 if row["days"] == 365 else 510)
        f.text(second, y, f"{e:.2%}", 16, 660, "muted", "end")
        f.text(end, y, f"{p:.2%}", 16, 740, "hit", "end")
        f.bar(a, middle - 7, b - a, 14, "track")
        if e:
            f.bar(a, middle - 7, (b - a) * e / ceiling, 14, "fill", 0)
        if p:
            f.bar(a, middle - 7, (b - a) * p / ceiling, 14, "hit", 0)
    if mobile:
        f.text(x, 596, "Each track spans 0–30%. Green shows hits.", 14, 540, "muted")
        f.text(x, 625, "Eligible dates have at least two visits", 15, 550)
        f.text(x, 647, "during the pulse and one outside.", 15, 550)
        f.text(x, 672, "Astropy and Rastropy agree on each fit.", 14, 640, "hit")
    else:
        f.line(x, 431, end, 431)
        f.text(
            x,
            459,
            "Eligible dates have at least two visits during the pulse and one outside.",
            16,
            520,
        )
        f.text(
            x,
            485,
            "The green portion shows recoveries. Both solvers returned the same boundaries.",
            16,
            610,
            "hit",
        )
    return f.svg()


def timing(summary, costs, mobile=False):
    pairs = (("cpu", "Whole experiment"), ("fit_cpu", "Fitting alone"))
    title = "How much time do the fits save?"
    description = " ".join(
        f"{label}. Astropy {duration(costs[k]['median']['stock'])}, "
        f"Rastropy {duration(costs[k]['median']['rust'])}. {decision(costs[k])}."
        for k, label in pairs
    )
    width, height, x = (410, 579, 18) if mobile else (964, 461, 29)
    f = Figure(width, height, title, description)
    end = width - x
    f.text(x, 40 if mobile else 46, title, 20 if mobile else 29, 720)
    n = summary["fits"]
    if mobile:
        f.text(x, 73, f"{n:,} fits  ·  Median CPU time", 15, 510, "muted")
        f.text(x, 96, "One CPU  ·  Eight measured rounds", 15, 510, "muted")
    else:
        f.text(
            x,
            80,
            f"{n:,} Bayesian Blocks fits  ·  One CPU  ·  Median of eight measured rounds",
            17,
            510,
            "muted",
        )
    maximum = max(costs["cpu"]["median"][k] for k in ("stock", "rust"))
    for i, (k, label) in enumerate(pairs):
        row = costs[k]
        y = 136 + 182 * i if mobile else 124 + 141 * i
        f.text(x, y, label, 16 if mobile else 20, 690)
        color = "hit" if row["decision"] == "Faster" else "change"
        f.text(end, y, decision(row), 15 if mobile else 20, 730, color, "end")
        for j, (name, arm, ink) in enumerate(
            (("Astropy", "stock", "stock"), ("Rastropy", "rust", "rust"))
        ):
            value = row["median"][arm]
            require(0 < value <= maximum, "timing scale")
            left, r = (x, end) if mobile else (x + 123, end - 148)
            h = y + (34 + 63 * j if mobile else 39 + 40 * j)
            middle = h + (19 if mobile else -6)
            f.text(x, h, name, 16, 630, ink)
            f.text(end, h, duration(value), 16, 710, ink, "end")
            f.bar(left, middle - 8, r - left, 16, "track")
            f.bar(left, middle - 8, (r - left) * value / maximum, 16, ink, 0)
    if mobile:
        f.line(x, 460, end, 460)
        f.text(x, 489, "Same scale for all bars. Lower is faster.", 15, 520, "muted")
        f.text(x, 517, "The whole job creates the pulses, fits", 15)
        f.text(x, 539, "both bands and scores recovery across", 15)
        f.text(x, 561, "the calendar. It starts with visit data.", 15)
    else:
        f.line(x, 375, end, 375)
        f.text(
            x,
            404,
            "The job starts with visit data and includes creating pulses and scoring recovery.",
            16,
        )
        f.text(
            x,
            433,
            "All bars share one scale from zero. Ratios use paired rounds. Lower times are faster.",
            16,
            520,
            "muted",
        )
    return f.svg()
