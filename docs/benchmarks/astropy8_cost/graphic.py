"""Pairs of zero-based bars for the two complete searches, with separate mobile typography."""

from docs.benchmarks.astropy8_cost import analysis as a
from docs.benchmarks.figures import Figure

NAMES = {"j1637": "One eclipse search", "infrared": "Infrared FITS to CSV"}
INPUTS = {"j1637": "6,535,967 periods", "infrared": "823 sources"}


def verdict(row):
    if row["decision"] == "Faster":
        return f"{row['ratio'][0]:.2f}× faster"
    if row["decision"] == "Slower":
        return "Slower"
    if row["decision"] == "Withheld":
        return "Unstable repeats"
    return "Inconclusive"


def duration(t, stage):
    if stage == "j1637":
        return f"{t:,.1f} s"
    return f"{t * 1000:,.0f} ms"


def description(results):
    details = []
    for host, label in a.PLATFORM.items():
        for stage, name in NAMES.items():
            row = results[host]["times"][stage]["cpu"]
            t1, t2 = (duration(row["median"][k], stage) for k in a.PRIMARY)
            details.append(f"{label}, {name}. Astropy {t1}, Rastropy {t2}. {verdict(row)}.")
    return " ".join(details)


def pair(f, x, y, width, row, stage, mobile):
    times = row["median"]
    m = max(times[k] for k in a.PRIMARY)
    bar_x = x + (79 if mobile else 88)
    span = width - (166 if mobile else 184)
    for j, (key, name) in enumerate((("stock", "Astropy"), ("rust", "Rastropy"))):
        center = y + j * 24
        f.text(x, center + 5, name, 14 if mobile else 15, 600, key)
        f.bar(bar_x, center - 6, span, 12, "track", 3)
        f.bar(bar_x, center - 6, span * times[key] / m, 12, key, 3)
        f.text(x + width, center + 5, duration(times[key], stage), 15, 650, "ink", "end")


def chart(results, mobile=False):
    w, h, pad = (386, 873, 17) if mobile else (974, 516, 26)
    f = Figure(w, h, "Astropy 8.0.3 and Rastropy on three platforms", description(results))
    f.text(pad, 30, "ASTROPY 8.0.3   /   RASTROPY", 13, 740, "muted")
    f.text(pad, 62, "Two searches on three platforms", 19 if mobile else 27, 760)
    f.text(
        pad, 87, "Median time on one CPU  ·  8 paired rounds", 14 if mobile else 16, 500, "muted"
    )
    if mobile:
        for i, (host, label) in enumerate(a.PLATFORM.items()):
            y = 117 + 225 * i
            f.line(pad, y - 12, w - pad, y - 12)
            f.text(pad, y + 14, label, 18, 730)
            for j, (stage, name) in enumerate(NAMES.items()):
                row = results[host]["times"][stage]["cpu"]
                y0 = y + 43 + 88 * j
                color = "hit" if row["decision"] == "Faster" else "muted"
                f.text(pad, y0, name, 14, 690)
                f.text(w - pad, y0, verdict(row), 14, 670, color, "end")
                pair(f, pad, y0 + 23, w - 2 * pad, row, stage, True)
        f.line(pad, 780, w - pad, 780)
        f.text(pad, 804, "6,535,967 periods  ·  823 infrared sources", 14, 530, "ink")
        f.text(pad, 829, "Pairs use separate scales starting at zero.", 13, 475, "muted")
        f.text(pad, 850, "Ratios require stable repeats.", 13, 475, "muted")
    else:
        for j, (stage, name) in enumerate(NAMES.items()):
            x = 211 + j * 382
            f.text(x, 126, name, 18, 730)
            f.text(x, 148, INPUTS[stage], 14, 480, "muted")
        for i, (host, label) in enumerate(a.PLATFORM.items()):
            y = 193 + i * 98
            f.line(pad, y - 29, w - pad, y - 29)
            f.text(pad, y + 12, label, 18, 710)
            for j, stage in enumerate(NAMES):
                row = results[host]["times"][stage]["cpu"]
                x = 211 + j * 382
                pair(f, x, y - 5, 354, row, stage, False)
                color = "hit" if row["decision"] == "Faster" else "muted"
                f.text(x, y + 49, verdict(row), 15, 700, color)
        f.line(pad, 461, w - pad, 461)
        f.text(
            pad,
            492,
            "Pairs use separate scales starting at zero. Ratios require stable repeats.",
            15,
            490,
            "muted",
        )
    return f.svg()
