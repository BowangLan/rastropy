"""Show disjoint credits on a shared zero-based scale."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.infrared_alerts import search


def recovery(rows, mobile=False):
    selected = [r for r in rows if r["setting"] == "flux50"]
    require(tuple(r["days"] for r in selected) == search.DAYS, "duration order")
    title = "What does one bright visit add?"
    desc = "Share of all flare start dates at +50% flux in both bands. " + " ".join(
        f"{r['days']} days, {r['two_visit']:.2%} with two visits and "
        f"{r['combined']:.2%} including single-visit reviews."
        for r in selected
    )
    width, height, x = (410, 690, 17) if mobile else (964, 510, 29)
    end = width - x
    f = Figure(width, height, title, desc)
    n = selected[0]["source_count"]
    if mobile:
        f.text(x, 36, title, 20, 710)
        f.text(x, 68, f"{n} field sources  ·  +50% flux in both bands", 15, 520, "muted")
        f.text(x, 93, "Share of all possible start dates", 15, 520, "muted")
        a, b, cap = x, end, 137
        split = (x + 173, x + 272, end)
    else:
        f.text(x, 46, title, 29, 720)
        f.text(
            x,
            81,
            f"{n} field sources  ·  +50% flux in W1 and W2  ·  Share of all possible start dates",
            17,
            510,
            "muted",
        )
        a, b, cap = x + 111, end - 350, 126
        split = (end - 214, end - 105, end)
    f.text(x, cap, "Days", 15, 640, "muted")
    for at, title, kind in zip(
        split, ("Two visits", "Added", "Total"), ("stock", "hit", "ink"), strict=True
    ):
        f.text(at, cap, title, 14 if mobile else 15, 690, kind, "end")
    if not mobile:
        for j in range(4):
            u = a + (b - a) * j / 3
            f.text(u, cap, f"{j * 10}%", 14, 540, "muted", "middle")
            f.line(u, cap + 10, u, cap + 293)
    for i, row in enumerate(selected):
        y = cap + (37 + 61 * i if mobile else 37 + 41 * i)
        mid = y + (21 if mobile else -6)
        p, e, total = (row[k] for k in ("two_visit", "added", "combined"))
        require(p >= 0 and e >= 0 and p + e == total <= 0.30, "recovery scale")
        primary = row["days"] == 90
        f.text(x, y, row["days"], 17, 740 if primary else 540)
        f.bar(a, mid - 8, b - a, 16, "track")
        scale = (b - a) / 0.30
        if p:
            f.bar(a, mid - 8, p * scale, 16, "stock", 0)
        f.bar(a + p * scale, mid - 8, e * scale, 16, "hit", 0)
        if p:
            f.bar(a + p * scale - 0.8, mid - 8, 1.6, 16, "light", 0)
        for at, value, kind in zip(split, (p, e, total), ("stock", "hit", "ink"), strict=True):
            f.text(
                at,
                y,
                f"{value:.2%}",
                16 if mobile else 17,
                720 if primary or kind == "ink" else 570,
                kind,
                "end",
            )
    if mobile:
        f.text(x, 599, "Each track spans 0–30%. The blue portion", 15, 540)
        f.text(x, 622, "needs two visits. Green adds one bright", 15, 540)
        f.text(x, 645, "visit with a separate baseline visit.", 15, 540)
        f.text(x, 674, "Simulated events on actual observation dates", 14, 530, "muted")
    else:
        f.line(x, 429, end, 429)
        f.text(
            x,
            459,
            "Blue requires two bright visits. "
            "Green adds a single bright visit with another visit outside.",
            16,
            530,
        )
        f.text(
            x,
            486,
            "Signals were simulated on observed dates. The two methods agreed on every fit.",
            15,
            520,
            "muted",
        )
    return f.svg()
