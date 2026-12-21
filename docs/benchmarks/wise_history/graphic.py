"""Accessible CPU comparisons and the review cost of two different alert policies."""

from docs.benchmarks.figures import Figure

RULES = (("plain", "All earlier visits", "change"), ("blocks", "Bayesian Blocks", "hit"))
METHODS = (
    ("astropy", "Astropy", "stock"),
    ("direct", "Rastropy import", "rust"),
    ("scope", "Rastropy scope", "rust"),
)


def status(item):
    if item["decision"] == "Withheld":
        return "Noisy"
    if item["decision"] == "Inconclusive":
        return "Unclear"
    return f"{item['ratio'][0]:.2f}×"


def timing(timing, mobile=False):
    title = "How long did the alerts take?"
    c = timing["comparisons"]
    total = c["direct"]["total"]["cpu"]
    description = (
        f"Astropy took {total['median']['astropy']:.3f} CPU seconds, "
        f"the direct Rastropy import {total['median']['direct']:.3f} seconds and "
        f"a Rastropy scope {c['scope']['total']['cpu']['median']['scope']:.3f} seconds. "
        "All three wrote identical decisions."
    )
    width, height, edge = (412, 683, 18) if mobile else (968, 557, 31)
    end = width - edge
    f = Figure(width, height, title, description)
    f.text(edge, 37 if mobile else 46, title, 22 if mobile else 30, 730)
    if mobile:
        f.text(edge, 68, "WISE  ·  17,978 Bayesian Blocks fits", 16, 510, "muted")
        f.text(edge, 94, "Median CPU seconds  ·  Shorter is faster", 15, 510, "muted")
        top = 137
    else:
        f.text(
            edge,
            80,
            "WISE  ·  17,978 Bayesian Blocks fits  ·  Median CPU seconds  ·  Shorter is faster",
            18,
            510,
            "muted",
        )
        top = 128
    for k, (stage, label) in enumerate(
        (
            ("total", "Prepare histories, fit and write alerts"),
            ("fit", "Check inputs and fit histories only"),
        )
    ):
        base = top + k * (239 if mobile else 191)
        f.text(edge, base, label, 17 if mobile else 21, 670)
        times = []
        for method, name, style in METHODS:
            result = c["scope" if method == "scope" else "direct"][stage]["cpu"]
            seconds = result["median"][method]
            times.append(
                (
                    method,
                    name,
                    style,
                    seconds,
                    "Reference" if method == "astropy" else status(result),
                )
            )
        maximum = max(x[3] for x in times)
        a, b = (edge, end) if mobile else (edge + 190, end - 246)
        for i, (_, name, style, value, ratio) in enumerate(times):
            y = base + (35 if mobile else 44) + i * (58 if mobile else 43)
            f.text(edge, y, name, 16 if mobile else 18, 650, style)
            f.text(
                end - (114 if mobile else 144),
                y,
                f"{value:.3f} s",
                16 if mobile else 18,
                610,
                "ink",
                "end",
            )
            f.text(
                end,
                y,
                ratio,
                15 if mobile else 18,
                660,
                "muted" if not i or "×" not in ratio else "hit",
                "end",
            )
            by = y + 11 if mobile else y - 14
            f.bar(a, by, b - a, 12 if mobile else 17, "track")
            f.bar(a, by, (b - a) * value / maximum, 12 if mobile else 17, style, 1)
        f.line(edge, base + (211 if mobile else 164), end, base + (211 if mobile else 164))
    if mobile:
        f.text(edge, 615, "8,989 identical decisions  ·  12 rounds", 16, 640)
        f.text(edge, 644, "Each ratio pairs runs on the same input.", 15, 510, "muted")
    else:
        f.text(
            edge,
            518,
            "8,989 identical decisions  ·  12 paired rounds  ·  Each group has a separate scale.",
            17,
            530,
            "muted",
        )
    return f.svg()


def alerts(summary, mobile=False):
    title = "How much review did each rule add?"
    obs = summary["observed"]["host"]
    desc = (
        f"On 582 flare hosts the single baseline flagged {obs['alerts']['plain']} visits. "
        f"Bayesian Blocks flagged {obs['alerts']['blocks']}. "
        f"First alerts matched the reference date on {obs['first']['plain']} and "
        f"{obs['first']['blocks']} hosts, respectively."
    )
    width, height, x = (412, 723, 18) if mobile else (968, 543, 31)
    f = Figure(width, height, title, desc)
    end = width - x
    if mobile:
        f.text(x, 35, "What changed with the baseline?", 20, 710)
        f.text(x, 66, "582 flare hosts  ·  Same two-band cutoff", 15, 510, "muted")
        top = 107
    else:
        f.text(x, 45, title, 30, 720)
        f.text(
            x,
            80,
            "582 WISE flare hosts  ·  Same two-band cutoff  ·  Each pair starts at zero",
            18,
            480,
            "muted",
        )
        top = 128
    for i, (key, label, scale) in enumerate(
        (
            ("first", "First alert within 90 days", 582),
            ("any", "Any alert within 90 days", 582),
            ("sources", "Hosts flagged at least once", 582),
            (
                "alerts",
                "Flagged visits including repeats",
                max(obs["alerts"][r] for r, *_ in RULES),
            ),
        )
    ):
        y = top + i * (139 if mobile else 87)
        f.text(x, y, label, 17 if mobile else 18, 680)
        left, right = (x + 159, end - 57) if mobile else (x + 509, end - 91)
        for j, (method, name, kind) in enumerate(RULES):
            v = obs[key][method]
            row = y + (36 if mobile else 0) + j * (36 if mobile else 29)
            f.text(x if mobile else x + 329, row, name, 15 if mobile else 17, 635, kind)
            f.bar(left, row - 12, right - left, 14, "track")
            f.bar(left, row - 12, (right - left) * v / scale, 14, kind)
            f.text(end, row, f"{v:,}", 16 if mobile else 18, 665, "ink", "end")
        f.line(x, y + (105 if mobile else 56), end, y + (105 if mobile else 56))
    if mobile:
        f.text(x, 663, "Dates use the published flare as reference.", 15, 530, "muted")
        f.text(x, 690, "Only the final pair counts repeat visits.", 15, 530, "muted")
    else:
        f.text(
            x,
            492,
            "The first three pairs count hosts out of 582. The last counts visits separately.",
            17,
            540,
        )
        f.text(
            x,
            521,
            "The two rules answer different questions from the timing comparison.",
            16,
            500,
            "muted",
        )
    return f.svg()
