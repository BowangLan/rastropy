"""Draw changes in contrast at the same later dates, keeping ties in the sample."""

import math
from fractions import Fraction

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.score_forecast import analysis as a


def sign(x, places=3):
    return f"{x:+.{places}f}".replace("-", "−")


def primary(rows, *, mobile=False):
    changes = [a.difference(r, 0, 1) for r in rows]
    changes = [c for c in changes if int(c["fraction"][0]) != 0]
    changes.sort(key=lambda c: Fraction(*map(int, c["fraction"])), reverse=True)
    stats = a.compare(rows, 0, 1)
    n = len(changes)
    require(n == stats["higher"] + stats["lower"] and n + stats["same"] == 33, "deltas")
    pitch = 33 if mobile else 32
    first = 190 if mobile else 178
    bottom = first + n * pitch
    w, h, pad = (426, bottom + 89, 18) if mobile else (962, bottom + 84, 30)
    right = w - pad
    left = pad + (104 if mobile else 161)
    end = right - (84 if mobile else 89)
    mid = (left + end) / 2
    span = max(1, math.ceil(max(abs(c["delta"]) for c in changes)))

    def x(value):
        return mid + value * (end - left) / (2 * span)

    title = "Do the predicted dips stand out?"
    alt = (
        f"Depth signal-to-noise versus likelihood, equal weights. Mean change "
        f"{sign(stats['delta'])}. {stats['higher']} contrasts rose, {stats['lower']} "
        f"fell and {stats['same']} were unchanged. "
        + ", ".join(f"{r['name']} {sign(r['delta'])}" for r in changes)
        + "."
    )
    f = Figure(w, h, title, alt)
    f.text(pad, 35 if mobile else 43, title, 20 if mobile else 29, 740)
    f.text(
        pad,
        64 if mobile else 76,
        "Depth SNR minus likelihood  ·  Equal weights"
        if mobile
        else "Change in dimming contrast, depth SNR minus likelihood  ·  Equal weights",
        15 if mobile else 18,
        540,
        "muted",
    )
    f.text(
        pad, 101 if mobile else 118, f"{stats['higher']} higher", 16 if mobile else 19, 720, "hit"
    )
    f.text(
        139 if mobile else 201,
        101 if mobile else 118,
        f"{stats['lower']} lower",
        16 if mobile else 19,
        720,
        "change",
    )
    f.text(
        right if mobile else 350,
        101 if mobile else 118,
        f"{stats['same']} unchanged",
        16 if mobile else 19,
        720,
        "muted",
        "end" if mobile else "start",
    )
    if not mobile:
        f.text(right, 118, "Mean change  " + sign(stats["delta"]), 19, 690, "ink", "end")
    else:
        f.text(pad, 132, "Mean contrast change across 33 stars", 14, 550)
        f.text(right, 132, sign(stats["delta"]), 15, 720, "ink", "end")
    f.text(pad, first - 24, "Binary", 14, 620, "muted")
    f.text(right, first - 24, "Change", 14, 620, "muted", "end")
    for k in (-1, 0, 1) if mobile else (-1, -0.5, 0, 0.5, 1):
        value = k * span
        f.line(x(value), first - 13, x(value), bottom - 13, "line" if value else "stem")
        label = "0" if value == 0 else sign(value, 1 if abs(value) % 1 else 0)
        f.text(x(value), first - 24, label, 14, 560, "muted", "middle")
    for i, r in enumerate(changes):
        value = r["delta"]
        y = first + i * pitch + 4
        style = "hit" if value > 0 else "change"
        f.text(pad, y + 5, r["name"], 14 if mobile else 17, 620)
        f.bar(min(mid, x(value)), y - 7, abs(x(value) - mid), 14, style, 2)
        f.text(right, y + 5, sign(value), 14 if mobile else 17, 680, style, "end")
    f.line(pad, bottom + 1, right, bottom + 1)
    if mobile:
        f.text(pad, bottom + 27, "45,673 ZTF observations from 2020–25.", 14, 530, "muted")
        f.text(pad, bottom + 50, "Only the stars with a change are shown.", 14, 530, "muted")
        f.text(
            pad, bottom + 72, "Each forecast keeps its original eclipse window.", 14, 530, "muted"
        )
    else:
        f.text(
            pad,
            bottom + 31,
            "Each bar compares two fixed predictions on the same later measurements.",
            17,
            510,
            "muted",
        )
        f.text(
            pad,
            bottom + 59,
            "45,673 ZTF observations from 2020–25. Only the stars with a change are shown.",
            17,
            510,
            "muted",
        )
    return f.svg()
