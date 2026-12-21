"""CPU totals and paired comparison intervals for the two Rust builds."""

import math

from docs.benchmarks.bls_wide.charts import NAMES
from docs.benchmarks.figures import Figure

COLORS = {"Faster": "hit", "Inconclusive": "muted", "Slower": "change", "Withheld": "muted"}


def ticks(rows):
    numbers = [1, 1.05]
    for r in rows.values():
        if r["sum"]["ratio"] is not None:
            numbers.extend(r["sum"]["ratio"])
    step = 0.05
    while True:
        bottom = min(1 - step, math.floor(min(numbers) / step) * step)
        n = max(3, math.ceil((max(numbers) - bottom) / step))
        if n <= 5:
            return [bottom + i * step for i in range(n + 1)]
        step *= 2


def minutes(times):
    return tuple(times["totals"][a] / 60e9 for a in ("avx2", "wide"))


def describe(key, row):
    a, b = minutes(row)
    r = row["sum"]
    text = f"{NAMES[key]}, {a:.2f} minutes with AVX2 and {b:.2f} with AVX-512."
    if r["ratio"] is None:
        return text + " Ratio withheld."
    mid, lo, hi = r["ratio"]
    return text + f" {mid:.3f}× ({lo:.3f}–{hi:.3f}). {r['decision']}."


def figure(sample, *, mobile=False):
    rows = {k: v["cpu"] for k, v in sample["settings"].items()}
    axis = ticks(rows)
    width, height = (416, 700) if mobile else (1024, 490)
    g = Figure(
        width,
        height,
        "Complete ZTF searches with AVX2 and AVX-512",
        " ".join(describe(k, v) for k, v in rows.items()),
    )
    x = 16 if mobile else 26
    left, right = (41, 375) if mobile else (504, 819)
    g.text(
        x, 30, f"ZTF   /   {len(sample['stars'])} SYSTEMS   /   TWO RUST BUILDS", 14, 700, "muted"
    )
    g.text(x, 65, "Same search, wider vectors", 23 if mobile else 30, 740)
    g.text(x, 93, "CPU minutes for both period bands", 16 if mobile else 18, 480)
    if mobile:
        g.text(x, 118, "AVX2 time ÷ AVX-512 time", 15, 590, "muted")
    else:
        g.text(998, 64, "AVX2 time ÷ AVX-512 time", 19, 580, "muted", "end")
        g.text(998, 93, "Above 1× favors AVX-512", 17, 500, "muted", "end")
        g.text(x, 140, "Weights and score", 15, 650, "muted")
        g.text(305, 140, "AVX2", 15, 650, "muted", "end")
        g.text(423, 140, "AVX-512", 15, 650, "muted", "end")
        g.text(998, 140, "Result", 15, 650, "muted", "end")

    def pos(v):
        return left + (v - axis[0]) * (right - left) / (axis[-1] - axis[0])

    for t in axis:
        label = "ink" if abs(t - 1.0) < 1e-9 else "muted"
        g.text(
            pos(t), 157 if mobile else 140, f"{t:.2f}×", 14 if mobile else 15, 600, label, "middle"
        )
        if not mobile:
            g.line(pos(t), 155, pos(t), 386, "stem" if label == "ink" else "line")

    for i, (key, data) in enumerate(rows.items()):
        y = 190 + i * 90 if mobile else 178 + i * 47
        a, b = minutes(data)
        item = data["sum"]
        result = item["decision"]
        color = COLORS[result]
        if key == "all":
            g.line(x, y - (22 if mobile else 24), width - x, y - (22 if mobile else 24))
        g.text(x, y, NAMES[key], 16 if mobile else 18, 710 if key == "all" else 570)
        if mobile:
            g.text(x, y + 22, f"AVX2  {a:.2f} min     AVX-512  {b:.2f} min", 14, 540, "muted")
            g.text(width - x, y + 22, result, 13, 570, color, "end")
            at = y + 50
            g.line(left, at, right, at)
            for t in axis:
                g.line(pos(t), at - 8, pos(t), at + 8, "stem" if abs(t - 1) < 1e-9 else "line")
        else:
            g.text(305, y, f"{a:.2f}", 17, 540, "ink", "end")
            g.text(423, y, f"{b:.2f}", 17, 540, "ink", "end")
            g.text(998, y + 13, result, 14, 570, color, "end")
            at = y - 5
        if item["ratio"] is None:
            g.text(width - x, y if mobile else y - 6, "Noisy", 16, 680, color, "end")
        else:
            point, low, high = item["ratio"]
            g.text(width - x, y if mobile else y - 6, f"{point:.3f}×", 18, 710, color, "end")
            g.bar(pos(low), at - 2, pos(high) - pos(low), 4, color)
            for end in [low, high]:
                g.bar(pos(end) - 1.5, at - 6, 3, 12, color)
            g.dot(pos(point), at, 7, "bg")
            g.dot(pos(point), at, 5.5, color)
    if mobile:
        g.text(x, 640, "Above 1× favors AVX-512.", 15, 660)
        g.text(x, 663, "Bars show 95% intervals across stars.", 15, 470, "muted")
        g.text(x, 685, "Errors use the reported uncertainties.", 15, 470, "muted")
    else:
        g.text(
            x, 426, "Dots show the ratio of totals. Bars show the 95% interval across stars.", 17
        )
        g.text(
            x,
            458,
            "Errors use the reported uncertainties. Each search used one CPU.",
            16,
            500,
            "muted",
        )
    return g.svg().encode()
