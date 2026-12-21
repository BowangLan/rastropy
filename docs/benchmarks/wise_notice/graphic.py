"""Draw a comparison of reviews needed and catalog dates retained at fixed flags."""

from docs.benchmarks.figures import Figure
from docs.benchmarks.wise_notice import tables


def chart(stats, *, mobile=False):
    rows = stats["host"]["blocks"]
    summary = rows["rise"]
    saved, lost = summary["saved"][0], summary["lost"][0]
    title = "Which WISE visits need review?"
    desc = (
        f"Start and rise saves {saved} reports but misses {lost} additional catalog dates. "
        "Counts for 582 catalog hosts using Bayesian Blocks. "
    )
    for k in tables.ORDER:
        desc += (
            f"{tables.POLICY[k]} sends {rows[k]['reports']:,} reports and matches "
            f"{rows[k]['matched']} hosts. "
        )
    w, h, margin = (424, 654, 20) if mobile else (984, 432, 26)
    f = Figure(w, h, title, desc)
    f.text(margin, 37 if mobile else 44, title, 21 if mobile else 30, 750)
    f.text(
        margin,
        66 if mobile else 78,
        "582 catalog hosts   ·   Same Bayesian Blocks fits",
        15 if mobile else 18,
        530,
        "muted",
    )
    for j, (key, label, color) in enumerate(
        [("reports", "Reports to review", "change"), ("matched", "Hosts with a match", "hit")]
    ):
        x = margin if mobile else 218 + j * 392
        top = 116 + j * 236 if mobile else 136
        f.text(x, top, label, 18 if mobile else 20, 700, color)
        left = 163 if mobile else x
        length = 174 if mobile else 279
        bound = rows["every"][key]
        for i, name in enumerate(tables.ORDER):
            y = top + (41 + i * 42 if mobile else 42 + i * 44)
            weight = 720 if name == "rise" else 540
            if mobile or not j:
                f.text(margin, y, tables.POLICY[name], 15 if mobile else 18, weight)
            count = rows[name][key]
            f.bar(left, y - 13, length, 14, "track")
            if count:
                f.bar(left, y - 13, length * count / bound, 14, color)
            right = w - margin if mobile else left + length + 70
            f.text(right, y, f"{count:,}", 16 if mobile else 18, weight, color, "end")
        if mobile and not j:
            f.line(margin, top + 193, w - margin, top + 193)
    f.line(margin, h - 103 if mobile else h - 88, w - margin, h - 103 if mobile else h - 88)
    text = f"Start and rise saves {saved} reviews and loses {lost} matches."
    if mobile:
        f.text(margin, h - 72, f"{saved} fewer reviews   ·   {lost} fewer matches", 16, 690)
        f.text(margin, h - 43, "A match needs one report within 90 days of", 14, 500, "muted")
        f.text(margin, h - 21, "the catalog date. Full bars show every flag.", 14, 500, "muted")
    else:
        f.text(margin, h - 53, text, 18, 700)
        f.text(
            margin,
            h - 22,
            "A match needs a report within 90 days of the catalog date. "
            "Each scale runs from zero to the every-flag total.",
            15,
            500,
            "muted",
        )
    return f.svg().encode()
