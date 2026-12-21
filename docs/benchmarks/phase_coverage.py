"""Minimum rotation tail attainable with fixed observation times and a fixed window."""

import math
from collections import defaultdict
from fractions import Fraction

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_selection import phases


def minimum(offsets, period, half):
    """Measure all rotations giving the original mask. Ignore isolated endpoints in lengths."""
    p, h = float(period), float(half)
    require(math.isfinite(p) and 0 < h < p / 2, "window")
    t = [float(x) for x in offsets]
    require(t and all(abs(x) <= p / 2 for x in t), "finite reduced offsets")
    ratios = [x.as_integer_ratio() for x in (p, h, *t)]
    scale = max(q for _, q in ratios)
    circle, radius, *points = (a * (scale // b) for a, b in ratios)
    # For each detection, form the arc where that detection agrees with the
    # fixed prediction. The required set is the intersection of all arcs.
    events = defaultdict(int)
    n_active = 0
    for point in points:
        start, end = (point - radius) % circle, (point + radius) % circle
        if abs(point) >= radius:
            start, end = end, start
        if start > end:
            n_active += 1
        events[start] += 1
        events[end] -= 1
    previous, measure, initial = 0, 0, n_active
    events[circle] = 0
    for right, step in sorted(events.items()):
        if n_active == len(t):
            measure += right - previous
        n_active += step
        previous = right
    require(initial == n_active and 0 <= measure <= circle, "arc intersection")
    return Fraction(measure, circle)


def diagnostic(times, fit, actual, divisor=1980):
    """Compute the exact bound and require a two-level signal to attain it."""
    require(type(divisor) is int and divisor > 0, "threshold denominator")
    n, m = actual["n"], actual["inside"]
    require(n == len(times), "detection count")
    if m is None or min(m, n - m) < 5:
        require(not actual["supported"], "coverage")
        return dict(
            possible=False, floor=None, fraction=None, reason="window" if m is None else "coverage"
        )
    p, mid, duration = (float(fit[k]) for k in ("days", "center", "duration"))
    t = np.asarray(times, dtype=np.float64)
    x = (t - mid + p / 2) % p - p / 2
    bound = minimum(x, p, duration / 2)
    signal = (np.abs(x) < duration / 2).astype(np.float64)
    require(signal.sum() == m, "original membership")
    # Independent rank-based sweep on ideal binary magnitudes. It must
    # attain this exact measure, including duplicate and boundary phases.
    ideal = phases.prediction(t, signal, fit)
    require(ideal["centered"] == m * (n - m), "ideal score")
    require(Fraction(*map(int, ideal["fraction"])) == bound, "attainable minimum")
    if "fraction" in actual:
        require(Fraction(*map(int, actual["fraction"])) >= bound, "impossible observed tail")
    possible = bound * divisor <= 1
    require(possible or not actual["supported"], "impossible phase result")
    return dict(
        possible=possible,
        floor=float(bound),
        fraction=[str(bound.numerator), str(bound.denominator)],
        reason="possible" if possible else "timing",
    )


def columns(d):
    a, b = d["fraction"] or (None, None)
    return dict(
        minimum_tail=d["floor"],
        minimum_numerator=a,
        minimum_denominator=b,
        threshold_attainable=d["possible"],
        limit_reason=d["reason"],
    )


def explanation(groups):
    lines = [
        "## Could the phase test have passed?",
        "",
        "This additional diagnostic keeps the original pass rule. Fix the observation "
        "times and eclipse window. Give every in-window point the same faint magnitude "
        "and every other point the same brighter magnitude. The resulting rotation "
        "fraction is the [lowest possible for that window](../PHASE.md). "
        "We checked it independently by intersecting the allowed arcs for every observation.",
        "",
        "| Forecast | Too few points or invalid window | Timing alone rules out a pass "
        "| Pass possible | Actual passes |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, entry in groups.items():
        limits = entry["limits"]
        missing = limits.get("coverage", 0) + limits.get("window", 0)
        timing, possible = limits.get("timing", 0), limits.get("possible", 0)
        passed = entry["supported"]
        require(missing + timing + possible == 33 and passed <= possible, "limits")
        lines.append(f"| {label} | {missing} | {timing} | {possible} | {passed} |")
    lines.extend(
        [
            "",
            "Pass possible means some assignment of magnitudes could pass on these dates. "
            "It gives no probability for a physical eclipse. This check does not change "
            "the observed tests or the denominator.",
        ]
    )
    return lines


def chart(rows, labels, period, mobile=False):
    """Each strip preserves catalog order. Shapes distinguish the three conditions."""
    from docs.benchmarks.figures import Figure

    require(len(rows) == 33 and len(labels) == 3, "three forecasts per star")
    counts = defaultdict(int)
    groups = []
    supported = 0
    for key, label in labels.items():
        cells = []
        for row in rows:
            fit = row["fits"][key]
            status = fit["limit"]["reason"]
            require(status in ("window", "coverage", "timing", "possible"), "forecast type")
            cells.append(status)
            counts[status] += 1
            supported += int(fit["phase"]["supported"])
        groups.append((label, cells))
    n = counts["possible"]
    missed = counts["coverage"] + counts["window"]
    time = counts["timing"]
    title = f"{n} of 99 forecasts could pass"
    desc = (
        f"{period} phase test. Of 99 predictions, {missed} lacked usable windows. "
        f"For {time} others too many shifts gave exactly the same observations. "
        f"{n} could have passed even in principle. {supported} passed on the data."
    )
    w, h, x = (386, 432, 17) if mobile else (942, 320, 28)
    right = w - x
    f = Figure(w, h, title, desc)
    f.text(x, 33 if mobile else 42, title, 21 if mobile else 25, 760)
    f.text(
        x if mobile else right,
        59 if mobile else 41,
        f"{period} phase test  ·  {supported} passed on the data",
        14 if mobile else 16,
        610,
        "muted",
        "start" if mobile else "end",
    )
    y = 96 if mobile else 85
    side = 21 if mobile else 18
    for i, (count, word, kind) in enumerate(
        (
            (missed, "Too few points", "fill"),
            (time, "Limited by timing", "change"),
            (n, "Pass possible", "hit"),
        )
    ):
        px = x if mobile else x + i * 295
        py = y + (i * 30 if mobile else 0)
        if kind == "hit":
            f.dot(px + side / 2, py - 5, side / 2, kind)
        elif kind == "change":
            f.bar(px, py - 5 - side * 0.2, side, side * 0.4, kind, 2)
        else:
            f.bar(px, py - 5 - side / 2, side, side, kind, 2)
        f.text(px + side + 12, py + 1, f"{count}  {word}", 15 if mobile else 16, 660)
    y += 94 if mobile else 53
    left = x if mobile else x + 121
    pitch = (right - left) / 33
    for label, cells in groups:
        f.text(x, y, label, 14 if mobile else 17, 710)
        if mobile:
            f.text(right, y, f"{cells.count('possible')} possible", 14, 630, "muted", "end")
        cy = y + (18 if mobile else -6)
        for i, key in enumerate(cells):
            mid = left + pitch * (i + 0.5)
            a = 0.73 * pitch
            if key == "possible":
                f.dot(mid, cy, a * 0.5, "hit")
            else:
                b = a * 0.4 if key == "timing" else a
                f.bar(mid - a / 2, cy - b / 2, a, b, "change" if key == "timing" else "fill", 1.5)
        y += 51 if mobile else 43
    if mobile:
        f.text(x, 366, "Columns follow the same 33 systems.", 14, 590, "muted")
        f.text(x, 390, "A timing limit means even perfect dimming", 13, 480, "muted")
        f.text(x, 410, "could not pass at these dates and this phase.", 13, 480, "muted")
    else:
        f.text(
            x,
            273,
            "Each column is one star. Every forecast keeps its original eclipse window.",
            15,
            570,
            "muted",
        )
        f.text(
            x,
            298,
            "A timing limit means even perfect dimming could not pass on these dates.",
            15,
            480,
            "muted",
        )
    return f.svg()
