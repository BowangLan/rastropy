"""Compare the speed of the same work and the held-out contrast for each prediction."""

from docs.benchmarks.eclipse_update import analysis as a
from docs.benchmarks.figures import Figure


def speed(cost):
    if cost["decision"] == "Faster":
        return f"{cost['ratio'][0]:.2f}× faster"
    return "Speedup withheld" if cost["decision"] == "Withheld" else cost["decision"]


def clock(x):
    return f"{x:.1f} s" if x < 60 else f"{int(x // 60)} m {x % 60:04.1f} s"


def chart(r, mobile=False):
    cpu = r["costs"]["cpu"]
    stock, rust = (cpu["median"][k] for k in ("stock", "rust"))
    d = r["contrasts"][0]
    title = "Updating 33 eclipse predictions"
    text = (
        f"Astropy took {stock:.2f} CPU seconds and Rastropy {rust:.2f} for the same 66 fits. "
        f"{speed(cpu)}. Extra photometry changed the average contrast by {d['delta']:+.3f}. "
        f"The score rose on {d['higher']} stars, fell on {d['lower']} and was equal on {d['same']}."
    )
    w, h, x = (386, 563, 17) if mobile else (942, 486, 28)
    right = w - x
    f = Figure(w, h, title, text)
    f.text(x, 31 if mobile else 42, title, 19 if mobile else 25, 775)
    f.text(
        x,
        53 if mobile else 69,
        "66 fits  ·  1,597,506 periods  ·  CPU time"
        if mobile
        else "66 local fits   ·   1,597,506 trial periods   ·   Median CPU time from CSV to CSV",
        13 if mobile else 16,
        510,
        "muted",
    )
    f.text(
        x if mobile else right,
        83 if mobile else 42,
        speed(cpu),
        18 if mobile else 23,
        760,
        "rust",
        "start" if mobile else "end",
    )
    start = x + (79 if mobile else 113)
    extent = right - start - (92 if mobile else 128)
    y = 112 if mobile else 104
    size = 14 if mobile else 18
    for name, series, value in (("Astropy", "stock", stock), ("Rastropy", "rust", rust)):
        f.text(x, y + 5, name, size, 710, series)
        f.bar(start, y - 8, extent, 16, "track", 4)
        f.bar(start, y - 8, extent * value / max(stock, rust), 16, series, 4)
        f.text(right, y + 5, clock(value), size, 740, series, "end")
        y += 36 if mobile else 39
    f.line(x, y - 10, right, y - 10)
    y += 22
    f.text(x, y, "Do extra years help predict dimming?", 17 if mobile else 21, 735)
    if mobile:
        f.text(x, y + 23, "2024–25  ·  9,656 new ZTF observations", 13, 520, "muted")
        f.text(x, y + 48, "Updated minus refined contrast, per star", 13, 570, "muted")
        y += 77
    else:
        f.text(right, y, "9,656 separate ZTF observations in 2024–25", 15, 590, "muted", "end")
        f.text(x, y + 28, "Updated minus refined contrast for each system", 16, 520, "muted")
        y += 56
    values = sorted(float(a.difference(row, *a.study.FITS)) for row in r["rows"])
    maxabs = max(map(abs, values))
    limit = next(v for v in (0.1, 0.2, 0.5, 1.0, 1.5, 2.0) if v >= maxabs)
    left = x + (39 if mobile else 56)
    step = (right - left) / len(values)
    dy = 59 if mobile else 54
    base = y + dy
    for sign, label in ((1, f"+{limit:g}"), (0, "0"), (-1, f"−{limit:g}")):
        pos = base - sign * dy
        f.text(left - 8, pos + 4, label, 12 if mobile else 14, 550, "muted", "end")
        f.line(left, pos, right, pos, "line" if sign else "stem")
    for i, change in enumerate(values):
        col = left + (i + 0.5) * step
        length = dy * change / limit
        color = "hit" if change > 0 else "change"
        if change == 0:
            f.dot(col, base, 2.3 if mobile else 3.8, "muted")
        else:
            end = base - length
            f.bar(col - step * 0.33, min(end, base), step * 0.66, abs(length), color, 1.7)
            f.dot(col, end, 2.3 if mobile else 3.7, color)
    y = base + dy + (29 if mobile else 32)
    f.text(x, y, f"{d['lower']} lower", size, 750, "change")
    f.text(w / 2, y, f"{d['same']} equal", size, 670, "muted", "middle")
    f.text(right, y, f"{d['higher']} higher", size, 750, "hit", "end")
    y += 34
    f.text(x, y, f"Mean change  {d['delta']:+.3f}", 17 if mobile else 19, 760)
    if mobile:
        f.text(x, y + 25, f"{d['common']} stars had enough data for both fits.", 13, 490, "muted")
        f.text(x, y + 51, "Positive contrast means fainter points inside.", 13, 490, "muted")
        f.text(x, y + 72, "Insufficient coverage contributes zero.", 13, 490, "muted")
    else:
        f.text(
            right,
            y,
            f"{d['common']} of 33 stars had enough observations for both scores.",
            15,
            550,
            "muted",
            "end",
        )
        f.text(
            x,
            y + 29,
            "Fainter in eclipse gives positive contrast. Inadequate coverage counts as zero.",
            15,
            460,
            "muted",
        )
    return f.svg()
