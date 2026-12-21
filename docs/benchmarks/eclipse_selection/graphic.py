"""Match individual recoveries to the source order and show recorded CPU costs."""

from docs.benchmarks.eclipse_selection import analysis, report, signals
from docs.benchmarks.eclipse_selection.sample import K
from docs.benchmarks.figures import Figure


def legend(fig, top, mobile):
    for x, name, style in (
        (16 if mobile else 28, "Screened hit", "hit"),
        (134 if mobile else 200, "Extra hit", "change"),
        (231 if mobile else 345, "Miss", "track"),
    ):
        fig.bar(x, top, 12, 13, style, radius=2)
        if style == "change":
            fig.dot(x + 6, top + 6.5, 2, "light")
        fig.text(x + 18, top + 12, name, 13 if mobile else 16, 550)


def mark(fig, x, y, side, row):
    if not row["eligible"]:
        fig.text(x + side / 2, y + side, "×", 13, 650, "ink", "middle")
    else:
        style = ("hit" if row["passes"] else "change") if row["hit"] else "track"
        fig.bar(x, y, side, side, style, radius=1.6)
        if style == "change":
            fig.dot(x + side / 2, y + side / 2, side / 6, "light")


def selection(result, rows, mobile=False):
    by_case = analysis.split(rows)
    title = "Which eclipses passed the screen?"
    desc = ["Each square is one of the same 64 stars in sample order."]
    for k in signals.DEPTH:
        s = result["cases"][k]["strategies"]
        desc.append(
            f"{report.LABELS[k]} depth. {s['screen']['hits']} after screening, "
            f"{s['extra']['hits']} additional, {s['all']['hits']} total."
        )
    box = (360, 533) if mobile else (930, 444)
    f = Figure(*box, title, " ".join(desc))
    x = 16 if mobile else 28
    f.text(x, 32 if mobile else 39, "Recovering injected eclipses", 19 if mobile else 26, 730)
    f.text(
        x,
        56 if mobile else 67,
        "Same 64 ZTF light curves in every test",
        14 if mobile else 18,
        500,
        "muted",
    )
    legend(f, 76 if mobile else 94, mobile)
    if not mobile:
        f.text(902, 106, "Screened  +  Extra  =  Total", 16, 620, "muted", "end")
    for i, (k, depth) in enumerate(signals.DEPTH.items()):
        s = result["cases"][k]["strategies"]
        count = f"{s['screen']['hits']}  +  {s['extra']['hits']}  =  {s['all']['hits']}"
        y = (127 + 89 * i) if mobile else (160 + 60 * i)
        if i == 3:
            f.line(x, y - (24 if mobile else 32), f.width - x, y - (24 if mobile else 32))
        label = report.LABELS[k] if k == "limit4" else f"{depth}× depth"
        f.text(x, y + 1, label, 15 if mobile else 18, 670)
        f.text(f.width - x, y + 1, count, 16 if mobile else 20, 680, "ink", "end")
        for j, row in enumerate(by_case[k]):
            a, b = divmod(j, K // 2)
            left = x + b * 10.3 if mobile else 204 + b * 15.5
            top = y + 16 + a * 13 if mobile else y - 20 + a * 16
            mark(f, left, top, 8.5 if mobile else 13, row)
    if mobile:
        f.text(x, 465, "Screened hits + extra hits = all recoveries.", 14, 520)
        f.text(x, 489, "×  Too few retained observations to fit.", 13, 500, "muted")
        f.text(x, 511, "Depth uses the median magnitude error.", 13, 500, "muted")
    else:
        f.text(
            x,
            391,
            "×  Too few observations after the magnitude cut. Each star keeps its position.",
            16,
            540,
        )
        f.text(
            x,
            418,
            "Depth uses the median magnitude error. Both implementations returned the same hits.",
            16,
            500,
            "muted",
        )
    return f.svg()


def cost(result, mobile=False):
    """One common linear time scale. Shorter bars correspond to lower CPU cost."""
    arms = (("stock", "Astropy"), ("rust", "Rastropy"))
    cases = result["cases"]
    hours = {
        (k, a): report.mins(r["strategies"]["all"], a, "cpu") / 60
        for k, r in cases.items()
        for a, _ in arms
    }
    maximum = max(hours.values())
    summary = [
        f"{report.LABELS[k]}. Astropy {hours[k, 'stock']:.2f}, "
        f"Rastropy {hours[k, 'rust']:.2f} CPU hours."
        for k in signals.CASES
    ]
    f = Figure(
        *((360, 639) if mobile else (930, 599)),
        "Time to search all eligible ZTF sources",
        " ".join(summary),
    )
    x = 16 if mobile else 28
    f.text(x, 32 if mobile else 40, "Cost of the full search", 20 if mobile else 26, 730)
    f.text(
        x,
        55 if mobile else 68,
        "CPU hours  ·  shorter is faster",
        15 if mobile else 18,
        500,
        "muted",
    )
    for j, (a, title) in enumerate(arms):
        offset = x + j * (122 if mobile else 160)
        f.bar(offset, 74 if mobile else 90, 24, 11, a)
        f.text(offset + 31, 85 if mobile else 102, title, 15 if mobile else 17, 650)
    for i, k in enumerate(signals.CASES):
        s = cases[k]["strategies"]["all"]
        y = (119 + 80 * i) if mobile else (148 + 64 * i)
        if i in (2, 5):
            f.line(x, y - (19 if mobile else 28), f.width - x, y - (19 if mobile else 28))
        label = report.LABELS[k] if k not in analysis.INJECTIONS else f"{signals.DEPTH[k]}× depth"
        f.text(x, y + (0 if mobile else 2), label, 15 if mobile else 18, 660)
        if mobile:
            f.text(344, y, f"{s['searches']} stars", 14, 500, "muted", "end")
        else:
            f.text(248, y + 2, f"{s['searches']} stars", 16, 500, "muted", "end")
        left, span = (x, 240) if mobile else (271, 513)
        for j, (a, _) in enumerate(arms):
            t = hours[k, a]
            top = y + 10 + j * 20 if mobile else y - 21 + j * 24
            f.bar(left, top, span * t / maximum, 12 if mobile else 14, a)
            f.text(f.width - x, top + 12, f"{t:.2f} h", 14 if mobile else 17, 660, a, "end")
    if mobile:
        f.text(x, 591, "One visit per case for each method.", 14, 510)
        f.text(x, 614, "Includes calls sent back to Astropy.", 14, 500, "muted")
    else:
        f.text(
            x,
            551,
            "One visit per case on each implementation. All searches include both period ranges.",
            16,
            520,
        )
        f.text(
            x,
            576,
            "Includes Astropy fallback. Excludes reading inputs, injections and follow-up.",
            16,
            500,
            "muted",
        )
    return f.svg()
