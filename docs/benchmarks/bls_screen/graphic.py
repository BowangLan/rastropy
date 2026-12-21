"""Two linear scales. Time required and searches completed under a fixed budget."""

from docs.benchmarks.bls_screen.analysis import CHECKS, NAMES
from docs.benchmarks.figures import Figure
from docs.benchmarks.keller_sample.graphic import display

COLOURS = {"stock": "stock", "preview": "hit", "rust": "rust"}


def chart(summary, *, mobile=False):
    w, h = (390, 628) if mobile else (960, 456)
    left = 18 if mobile else 32
    right = w - left
    cost = summary["costs"]["cpu"]
    seconds = cost["seconds"]
    limit = summary["budgets"]["30"]
    bars = display(cost["sum"]["scores"]["stock"])
    text = " ".join(
        f"{NAMES[a]} took {seconds[a] / 60:.2f} CPU minutes. In 30 minutes "
        f"it ran {limit[a]['hits']['n']} stars, matching {limit[a]['hits']['direct']} periods."
        for a in CHECKS
    )
    fig = Figure(w, h, "Search 33 known eclipsing binaries", text)
    fig.text(left, 34 if mobile else 42, "33 ZTF binaries", 23 if mobile else 27, 730)
    fig.text(right, 33 if mobile else 42, bars, 15 if mobile else 23, 710, "rust", "end")
    fig.text(
        left,
        59 if mobile else 69,
        "Total CPU time · shorter is faster"
        if mobile
        else "Total CPU time for 428,950,215 trial periods · shorter is faster",
        15 if mobile else 17,
        480,
        "muted",
    )
    top = max(seconds[a] for a in CHECKS)
    x = left if mobile else 219
    width = right - x if mobile else right - 136 - x
    for i, a in enumerate(CHECKS):
        y = 90 + i * 62 if mobile else 111 + 44 * i
        colour = COLOURS[a]
        fig.text(left, y, NAMES[a], 16 if mobile else 17, 680, colour)
        fig.text(right, y, f"{seconds[a] / 60:.2f} min", 16 if mobile else 18, 690, "ink", "end")
        y += 10 if mobile else -16
        height = 15 if mobile else 21
        fig.bar(x, y, width, height, "track", 4)
        fig.bar(x, y, width * seconds[a] / top, height, colour, 4)
    fig.line(left, 266 if mobile else 231, right, 266 if mobile else 231)
    fig.text(
        left, 304 if mobile else 269, "What fits in 30 CPU minutes?", 19 if mobile else 22, 700
    )
    fig.text(
        left,
        329 if mobile else 295,
        "Each tile is one star, in a fixed order."
        if mobile
        else "Same star order. A dot marks a period match. Gray stars have yet to run.",
        14 if mobile else 16,
        470,
        "muted",
    )
    if mobile:
        fig.text(left, 351, "Dot = period match. Gray = waiting.", 14, 470, "muted")
    for i, a in enumerate(CHECKS):
        y = 387 + i * 71 if mobile else 334 + 42 * i
        colour = COLOURS[a]
        keys = limit[a]["indices"]
        n, matches = len(keys), limit[a]["hits"]["direct"]
        fig.text(left, y, NAMES[a], 15 if mobile else 17, 680, colour)
        result = f"{n} done · {matches} match" + ("" if matches == 1 else "es")
        fig.text(right, y, result, 14 if mobile else 16, 610, "ink", "end")
        start = y + 11 if mobile else y - 17
        step = (right - x if mobile else right - 207 - x) / 33
        height = 20 if mobile else 23
        for j, idx in enumerate(summary["order"]):
            row = summary["systems"][idx]
            found = j < n
            pos = x + j * step
            fig.bar(pos, start, step - 2, height, colour if found else "track", 2)
            if found and row["labels"][row["ref"]]["direct"]:
                fig.dot(pos + (step - 2) / 2, start + height / 2, 2.6 if mobile else 4, "light")
    if mobile:
        fig.text(left, 600, "One CPU · both full grids per star", 14, 500, "muted")
    return fig.svg()
