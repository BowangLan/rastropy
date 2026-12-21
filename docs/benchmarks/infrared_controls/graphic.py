"""Separate observed leads, injected events and implementation costs."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure

LABELS = (
    ("host_flag", "Flare hosts", "hit"),
    ("field_flag", "Nearby sources", "change"),
    ("preexisting", "Before injection", "fill"),
    ("hit4", "4 × median error", "hit"),
    ("hit8", "8 × median error", "hit"),
)


def outcomes(data, *, mobile=False):
    summary = data["stats"]
    counts = summary["counts"]
    n = counts["n"]
    w, h, x = (410, 690, 19) if mobile else (974, 520, 29)
    r = w - x
    title = "Which sources would get a closer look?"
    alt = (
        f"Among {n} pairs, the original search flagged {counts['field_flag']} nearby sources "
        f"and {counts['host_flag']} published flare hosts. Overlap with the selected two "
        f"visits occurred in {counts['preexisting']} before an injection, "
        f"{counts['hit4']} at four times and {counts['hit8']} at eight times the median error."
    )
    f = Figure(w, h, title, alt)
    if mobile:
        f.text(x, 35, "Which sources would get", 23, 730)
        f.text(x, 64, "a closer look?", 23, 730)
        f.text(x, 95, f"{n:,} pairs  ·  WISE and NEOWISE", 15, 520, "muted")
        f.text(x, 136, "Flagged in the observations", 19, 710)
        f.text(x, 161, "Both bands bright for at least two visits", 15)
        f.line(x, 335, r, 335)
        f.text(x, 371, "Two visits in each nearby source", 19, 710)
        f.text(x, 396, "How often did a flag overlap those visits?", 15)
        rows = (198, 268, 433, 503, 573)
    else:
        f.text(x, 47, title, 29, 740)
        f.text(
            x,
            79,
            f"{n:,} matched pairs  ·  WISE and NEOWISE  ·  Each bar shows a share of all {n:,}",
            18,
            500,
            "muted",
        )
        f.text(x, 126, "Flagged in the observations", 20, 720)
        f.text(r, 126, "Both bands bright for at least two visits", 16, 500, "muted", "end")
        f.line(x, 243, r, 243)
        f.text(x, 285, "Two fixed visits per nearby source", 20, 720)
        f.text(r, 285, "How often did a flag overlap those visits?", 16, 500, "muted", "end")
        rows = (169, 210, 328, 369, 410)
    for (key, label, color), y in zip(LABELS, rows, strict=True):
        m, lo, hi = summary["intervals"][key]
        require(m == counts[key] / n and 0 <= lo <= hi <= 1, "outcome interval")
        start, end = (x, r) if mobile else (x + 192, r - 199)
        mid = y + 24 if mobile else y - 6
        f.text(x, y, label, 15 if mobile else 17, 620)
        f.text(r, y, f"{counts[key]} / {n}   ·   {m:.1%}", 15 if mobile else 17, 660, color, "end")
        f.bar(start, mid - 8, end - start, 16, "track")
        a = (end - start) * m
        f.bar(start, mid - 8, a, 16, color, min(2, a / 2))
        left, right = (start + (end - start) * v for v in (lo, hi))
        f.bar(left - 1, mid - 1, right - left + 2, 2, "ink", 0)
        for endmark in (left, right):
            f.bar(endmark - 1, mid - 5, 2, 10, "ink", 0)
    if mobile:
        f.text(x, 644, f"All bars span 0–100% of {n} pairs.", 14, 520, "muted")
        f.text(x, 669, "Whiskers show paired 95% intervals.", 14, 520, "muted")
    else:
        f.text(
            x, 462, "Bars run from 0 to 100%. Whiskers show paired 95% intervals.", 16, 550, "muted"
        )
        f.text(
            x,
            491,
            f"{counts['attempted']} sources had enough visits for injections. All pairs count.",
            16,
        )
    return f.svg()


def decision(row):
    if row["decision"] in ("Faster", "Slower"):
        label = "faster" if row["decision"] == "Faster" else "as fast"
        return f"{row['ratio'][0]:.2f}× {label}"
    return "Unstable repeats" if row["decision"] == "Withheld" else "Inconclusive"


def duration(seconds):
    return f"{seconds:.2f} s" if seconds >= 1 else f"{seconds * 1e3:.2f} ms"


def comparison(data, *, mobile=False):
    records = data["costs"]
    n = data["inputs"]["sizes"][0]
    fits = data["head"]["fits"]
    count = data["stats"]["counts"]
    title = "How much time goes into the fits?"
    desc = " ".join(
        f"{label} took {duration(item['median']['stock'])} with Astropy "
        f"and {duration(item['median']['rust'])} with Rastropy."
        for key, label in (("cpu", "FITS to CSV"), ("fit_cpu", "Bayesian Blocks"))
        for item in [records[key]]
    )
    width, height, x = (410, 559, 19) if mobile else (974, 448, 29)
    r = width - x
    f = Figure(width, height, title, desc)
    if mobile:
        f.text(x, 35, "How much time goes", 23, 730)
        f.text(x, 64, "into the fits?", 23, 730)
        f.text(x, 96, f"{n:,} exposures  ·  {fits:,} fits  ·  One CPU", 15)
    else:
        f.text(x, 48, title, 29, 730)
        f.text(
            x,
            82,
            f"{n:,} exposures  ·  {fits:,} fits  ·  Eight paired rounds  ·  Median CPU time",
            18,
            500,
            "muted",
        )
    scale = max(records["cpu"]["median"][arm] for arm in ("stock", "rust"))
    for i, (key, name) in enumerate((("cpu", "FITS to CSV"), ("fit_cpu", "Bayesian Blocks"))):
        row = records[key]
        y = 142 + i * 159 if mobile else 131 + i * 135
        f.text(x, y, name, 16 if mobile else 19, 710)
        color = "rust" if row["decision"] == "Faster" else "muted"
        f.text(r, y, decision(row), 15 if mobile else 20, 700, color, "end")
        start, stop = (x + 80, r - 99) if mobile else (x + 116, r - 127)
        for j, (arm, label) in enumerate((("stock", "Astropy"), ("rust", "Rastropy"))):
            mid = y + (38 + j * 46 if mobile else 35 + j * 36)
            value = row["median"][arm]
            require(0 < value <= scale, "fit times")
            bar = (stop - start) * value / scale
            f.text(x, mid, label, 15 if mobile else 17, 630, arm)
            f.bar(start, mid - 15, stop - start, 18, "track")
            f.bar(start, mid - 15, bar, 18, arm, min(2, bar / 2))
            f.text(r, mid, duration(value), 15 if mobile else 18, 630, "ink", "end")
        f.line(x, y + (119 if mobile else 102), r, y + (119 if mobile else 102))
    a, b = count["host_flag"], count["field_flag"]
    if mobile:
        f.text(x, 459, f"Both flagged {a} hosts and", 18, 700)
        f.text(x, 485, f"{b} nearby sources.", 18, 700)
        f.text(x, 518, "Eight paired rounds  ·  Median CPU time", 14, 500, "muted")
        f.text(x, 541, "Same scale throughout. No injections.", 14, 500, "muted")
    else:
        f.text(
            x,
            402,
            f"Both flagged {a} hosts and {b} nearby sources. All boundaries matched.",
            19,
            690,
        )
        f.text(
            x,
            430,
            "All four bars start at zero and use the same scale. No injections enter the timing.",
            16,
            510,
            "muted",
        )
    return f.svg()


def retention(result, mobile=False):
    """Counts on a common zero to n scale. Each stage requires all the preceding ones."""
    steps = result["retention"]
    totals = result["visits"]
    n = totals["field"]["0"]
    require(n == totals["host"]["0"], "paired sources")
    rows = []
    for stage, title in (
        ("all", "In the archives"),
        ("w1", "Through the W1 cut"),
        ("w2", "After the W2 cut"),
    ):
        rows.append((title, steps[stage]["host"]["sources"], steps[stage]["field"]["sources"]))
    for k, label in (
        (1, "At least one visit"),
        (2, "Enough to fit"),
        (4, "Four or more visits"),
        (8, "Eight or more visits"),
    ):
        rows.append((label, totals["host"][str(k)], totals["field"][str(k)]))
    w, h, x = (410, 676, 20) if mobile else (974, 563, 30)
    title = "Which sources can we fit?"
    desc = (
        "Count of sources surviving each cut. "
        + ". ".join(f"{label}, {u} hosts and {v} nearby sources" for label, u, v in rows)
        + "."
    )
    f = Figure(w, h, title, desc)
    right = w - x
    f.text(x, 36 if mobile else 45, title, 20 if mobile else 29, 725)
    f.text(
        x,
        64 if mobile else 76,
        f"{n} pairs  ·  First two WISE bands",
        15 if mobile else 18,
        475,
        "muted",
    )
    for j, (name, style) in enumerate((("Flare hosts", "hit"), ("Nearby sources", "change"))):
        xx = x + (150 if mobile else 204) * j
        yy = 94 if mobile else 112
        f.bar(xx, yy - 12, 16, 13, style, 3)
        f.text(xx + 24, yy, name, 15 if mobile else 18, 640)
    for i, (name, left, value) in enumerate(rows):
        y = (127 + 72 * i) if mobile else (154 + 51 * i)
        f.text(x, y if mobile else y + 5, name, 15 if mobile else 18, 710 if i == 4 else 520)
        x0 = x if mobile else 280
        width = right - x0 - (53 if mobile else 69)
        for pos, (total, style) in enumerate(((left, "hit"), (value, "change"))):
            yy = y + (9 + 18 * pos if mobile else -19 + 23 * pos)
            height = 12 if mobile else 14
            f.bar(x0, yy, width, height, "track", 3)
            if total:
                f.bar(x0, yy, width * total / n, height, style, 3)
            f.text(right, yy + height, total, 14 if mobile else 17, 690, style, "end")
    f.line(x, h - 71, right, h - 71)
    if mobile:
        f.text(x, h - 43, "Each visit needs three clean exposures.", 14, 540)
        f.text(x, h - 19, "Here, a fit needs at least two visits.", 14, 540)
    else:
        f.text(
            x,
            h - 42,
            "Each visit needs three clean exposures. We fit sources with at least two visits.",
            17,
            540,
        )
        f.text(
            x,
            h - 17,
            "The two-visit flare injection needs four visits, including one on either side.",
            16,
            480,
            "muted",
        )
    return f.svg()
