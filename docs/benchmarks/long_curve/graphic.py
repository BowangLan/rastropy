"""Show medians on a labeled log time axis and every measured range without extrapolation."""

import math

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.long_curve import analysis as a

COLOR = {"A": "stock", "D": "rust", "S": "hit"}
TICKS = (
    (0.01, "10 ms"),
    (0.1, "100 ms"),
    (1, "1 s"),
    (10, "10 s"),
    (60, "1 min"),
    (600, "10 min"),
    (3600, "1 h"),
    (36000, "10 h"),
)


def duration(x):
    if x < 1:
        return f"{1000 * x:.1f} ms"
    if x < 60:
        return f"{x:.2f} s"
    if x < 3600:
        m, s = divmod(round(x), 60)
        return f"{m} m {s:02d} s"
    h, m = divmod(round(x / 60), 60)
    return f"{h} h {m:02d} m"


def summary(r):
    c = r["full"]["cpu"]["comparisons"]
    out = []
    for k in a.CANDIDATES:
        name = "Direct" if k == "D" else "Scope"
        if c[k]["status"] == "Faster":
            out.append(f"{name} {c[k]['ratio'][0]:,.1f}×")
        elif c[k]["status"] == "Withheld":
            out.append(f"{name} unstable")
        else:
            out.append(f"{name} inconclusive")
    if all(v["status"] == "Withheld" for v in c.values()):
        return "Speedups withheld"
    return "  ·  ".join(out)


def chart(results, mobile=False):
    w, h, x = (386, 654, 16) if mobile else (942, 507, 27)
    title = "Bayesian Blocks on one long light curve"
    desc = "Full CPU time in matched runs. " + " ".join(
        f"{n:,} samples. "
        + ", ".join(
            f"{a.ARMS[k]} {duration(r['median'])}"
            for k, r in results[n]["full"]["cpu"]["times"].items()
        )
        + f". {summary(results[n])}."
        for n in a.SIZES
    )
    f = Figure(w, h, title, desc)
    f.text(
        x,
        32 if mobile else 41,
        "One long Bayesian Blocks fit" if mobile else title,
        21 if mobile else 25,
        770,
    )
    f.text(
        x,
        56 if mobile else 68,
        "CPU time  ·  Data generation through edge checks"
        if mobile
        else "Median CPU time from generating the light curve to checking the fitted edges",
        13 if mobile else 16,
        510,
        "muted",
    )
    start = x if mobile else x + 168
    end = w - x if mobile else w - x - 129
    hi = max(d["high"] for r in results.values() for d in r["full"]["cpu"]["times"].values())
    lo = min(d["low"] for r in results.values() for d in r["full"]["cpu"]["times"].values())
    low = math.log(min(0.01, lo))
    size = math.log(max(36000, hi)) - low

    def pos(t):
        return start + (end - start) * (math.log(t) - low) / size

    for n, y in zip(a.SIZES, ((96, 357) if mobile else (106, 307)), strict=True):
        r = results[n]
        group = f"{n:,} samples   ·   {len(r['rounds'])} rounds"
        f.text(x, y, group, 16 if mobile else 18, 750)
        if mobile:
            f.text(x, y + 22, summary(r), 13, 580, "muted")
        else:
            f.text(w - x, y, summary(r), 16, 660, "muted", "end")
        top = y + (70 if mobile else 38)
        pitch = 54 if mobile else 39
        height = pitch * 2
        for t, label in TICKS:
            if mobile and t not in (0.01, 1, 60, 3600, 36000):
                continue
            px = pos(t)
            anchor = "start" if t == 0.01 else "end" if t == 36000 else "middle"
            if not mobile:
                f.line(px, top - 14, px, top + height + 10)
            f.text(px, top + height + 30, label, 12 if mobile else 13, 540, "muted", anchor)
        for j, key in enumerate(a.ARMS):
            t = r["full"]["cpu"]["times"][key]
            py = top + j * pitch
            color = COLOR[key]
            offset = -15 if mobile else 5
            f.text(x, py + offset, a.ARMS[key], 14 if mobile else 16, 660, color)
            f.text(
                w - x, py + offset, duration(t["median"]), 14 if mobile else 16, 760, color, "end"
            )
            left, right, dot = map(pos, (t["low"], t["high"], t["median"]))
            require(start - 1e-6 <= left <= dot <= right <= end + 1e-6, "time plot")
            f.line(start, py, end, py)
            f.bar(left, py - 2.5, right - left, 5, color, 2)
            for px in (left, right):
                f.bar(px - 1, py - 6, 2, 12, color, 0.5)
            f.dot(dot, py, 5.6, color)
            f.dot(dot, py, 1.8, "light")
        if n == a.SIZES[0]:
            f.line(x, y + (229 if mobile else 169), w - x, y + (229 if mobile else 169))
    if mobile:
        f.text(x, h - 42, "Log scale  ·  Dot shows median, line shows range", 13, 610, "muted")
        f.text(x, h - 19, "Both methods must repeat within 5% for a ratio.", 13, 510, "muted")
    else:
        f.text(
            x,
            h - 28,
            "Log time scale   ·   Median and range. Each method must repeat within 5% for a ratio.",
            14,
            560,
            "muted",
        )
    return f.svg()
