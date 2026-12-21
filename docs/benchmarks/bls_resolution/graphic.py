"""Show the two measured budgets and all first-peak outcomes in the primary group."""

from docs.benchmarks.bls_resolution import analysis, study
from docs.benchmarks.figures import Figure


def budget_caption(timing):
    decision = timing["verdict"]
    saving = abs(timing["delta"][0])
    if decision == "Fits":
        return f"{saving:.1f} CPU min left"
    if decision == "Exceeds":
        return f"{saving:.1f} CPU min over"
    return "Unstable repeats" if decision == "Withheld" else "Inconclusive"


def square(fig, x, y, size, result):
    style = "hit" if result["match"] else "change" if result["any_match"] else "track"
    fig.bar(x, y, size, size, style, radius=size * 0.19)
    if result["match"]:
        fig.dot(x + size / 2, y + size / 2, size * 0.165, "light")
    elif result["any_match"]:
        fig.bar(x + size * 0.225, y + size * 0.415, size * 0.55, size * 0.17, "light", radius=0.4)


def chart(result, mobile=False):
    primary = [r for r in result["rows"] if r["subset"]]
    cpu = result["budget"]["cpu"]
    outcomes = result["science"]["primary"]
    supported = result["science"]["all"]
    title = "A finer search for eclipses"
    summary = (
        "Astropy used the original grid. Rastropy evaluated four times the frequency density. "
        f"{budget_caption(cpu)}. The first peaks matched "
        + ", ".join(str(outcomes[q]["match"]) for q in analysis.DENSITIES)
        + " of 15 published periods at the original, twice and fourfold density."
    )
    w, h, pad = (386, 587, 17) if mobile else (942, 478, 28)
    f = Figure(w, h, title, summary)
    right = w - pad
    f.text(pad, 35 if mobile else 41, title, 21 if mobile else 28, 700)
    if mobile:
        f.text(pad, 58, "33 known binaries  ·  1 CPU  ·  ZTF", 14, 470, "muted")
        f.text(pad, 84, budget_caption(cpu), 17, 700, "ink")
    else:
        f.text(right, 40, budget_caption(cpu), 21, 680, "ink", "end")
        f.text(
            pad,
            70,
            "33 known binaries  ·  One CPU  ·  Both grids checked with Astropy",
            17,
            460,
            "muted",
        )
    maximum = max(cpu["total"][k] for k in ("stock", "rust"))
    for i, (arm, name, q) in enumerate((("stock", "Astropy", 1), ("rust", "Rastropy", 4))):
        y = 113 + i * 60 if mobile else 110 + i * 49
        value = cpu["total"][arm]
        label = f"{name}  ·  {q}× grid"
        amount = f"{value / analysis.MINUTE:.1f} min"
        f.text(pad, y, label, 15 if mobile else 18, 650, arm)
        f.text(right, y, amount, 15 if mobile else 18, 660, arm, "end")
        x = pad if mobile else 225
        bar_y = y + 9 if mobile else y - 17
        length = (right - x) if mobile else (right - 116 - x)
        f.bar(x, bar_y, length, 15 if mobile else 21, "track", radius=4)
        f.bar(x, bar_y, length * value / maximum, 15 if mobile else 21, arm, radius=4)
    y = 225 if mobile else 202
    f.text(
        pad,
        y,
        "429 million vs. 1.72 billion periods"
        if mobile
        else f"{sum(study.TOTALS[1]):,} vs. {sum(study.TOTALS[4]):,} periods  ·  Unequal workloads",
        14 if mobile else 16,
        480,
        "muted",
    )
    f.line(pad, y + 17, right, y + 17)
    top = y + 49 if mobile else y + 53
    f.text(pad, top, "Matches to 15 published periods", 17 if mobile else 22, 700)
    style = (
        (0, {"match": True, "any_match": True}, "First peak"),
        (119 if mobile else 149, {"match": False, "any_match": True}, "Tie only"),
        (220 if mobile else 290, {"match": False, "any_match": False}, "Miss"),
    )
    for offset, case, name in style:
        x = pad + offset
        square(f, x, top + 15, 14 if mobile else 17, case)
        f.text(
            x + (20 if mobile else 24),
            top + (27 if mobile else 29),
            name,
            13 if mobile else 15,
            480,
        )
    if not mobile:
        f.text(right, top + 27, "Later support", 16, 650, "ink", "end")
        f.text(right, top + 48, "All 33 systems", 14, 440, "muted", "end")
    for i, q in enumerate(analysis.DENSITIES):
        yy = top + (65 + i * 37 if mobile else 70 + i * 38)
        f.text(pad, yy, f"{q}×", 15 if mobile else 18, 650)
        x = pad + (34 if mobile else 64)
        dx = 16 if mobile else 33
        size = 13 if mobile else 26
        for j, r in enumerate(primary):
            square(f, x + dx * j, yy - (12 if mobile else 19), size, r["fits"][q])
        f.text(
            right if mobile else 694,
            yy,
            f"{outcomes[q]['match']} / 15",
            15 if mobile else 18,
            650,
            "ink",
            "end",
        )
        if not mobile:
            f.text(right, yy, f"{supported[q]['supported']} / 33", 18, 650, "ink", "end")
    if mobile:
        f.text(pad, 445, "One original frequency step at every density.", 14, 460, "muted")
        f.line(pad, 461, right, 461)
        f.text(pad, 492, "Predicted dips in later data", 17, 670)
        for j, q in enumerate(analysis.DENSITIES):
            x = pad + 122 * j
            f.text(x, 521, f"{q}× grid", 14, 520, "muted")
            f.text(x, 547, f"{supported[q]['supported']} / 33", 18, 680)
        f.text(pad, 571, "36,017 later detections  ·  No refit", 13, 450, "muted")
    else:
        f.text(
            pad,
            451,
            "One original step at every density. Later support uses 36,017 new observations.",
            16,
            450,
            "muted",
        )
    return f.svg()
