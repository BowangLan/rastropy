"""One fixed column per target, in the same order as the published binary study."""

from itertools import groupby

from docs.benchmarks.figures import Figure


def plot(rows, total, small=False):
    w, h, x = (410, 482, 18) if small else (980, 393, 30)
    n = len(rows)
    moved = total["changes"]["mask"]
    title = "Which observations fall inside the eclipse?"
    subtitle = (
        f"After rounding trial frequencies to 32 bits, {moved} of {n} selected masks"
        f" changed. {total['changed_match']} of {total['in_range']} in-range periods"
        " switched match status."
    )
    f = Figure(w, h, title, subtitle)
    r = w - x
    f.text(x, 31 if small else 36, "ZTF   /   33 KNOWN SYSTEMS", 13 if small else 15, 700, "muted")
    if small:
        f.text(x, 66, "Which observations fall", 24, 750)
        f.text(x, 95, "inside the eclipse?", 24, 750)
        f.text(x, 125, "Round trial frequencies from 64 bits to 32.", 15)
        f.text(x, 147, "Fit both grids in 64 bits on the same data.", 15)
    else:
        f.text(x, 78, title, 30, 750)
        f.text(
            x,
            110,
            "Round trial frequencies from 64 bits to 32. "
            "Fit both grids in 64 bits on the same data.",
            18,
        )
    left, right = (x, r) if small else (258, 835)
    dx = 10 if small else 16
    gap = (right - left - n * dx) / 2
    groups = [(name, list(items)) for name, items in groupby(rows, lambda a: a["table"])]
    x0 = left
    for group, items in groups:
        f.text(
            x0 + dx * len(items) / 2,
            180 if small else 159,
            f"Table {group}",
            12 if small else 15,
            650,
            "muted",
            "middle",
        )
        x0 += dx * len(items) + gap
    fields = (
        ("Winning trial changed", "pair"),
        ("Eclipse mask changed", "mask"),
        ("Selection changed", "post"),
    )
    for j, (label, key) in enumerate(fields):
        y = 205 + 61 * j if small else 194 + 48 * j
        f.text(x, y + (0 if small else 4), label, 15 if small else 17, 650)
        f.text(
            r,
            y + (0 if small else 4),
            f"{total['changes'][key]} of {n}",
            15 if small else 18,
            720,
            "change" if total["changes"][key] else "muted",
            "end",
        )
        x0 = left
        for _, items in groups:
            for s in items:
                cx, cy = x0 + dx / 2, y + (17 if small else -2)
                if s["changed"][key]:
                    d = 8 if small else 13
                    f.bar(cx - d / 2, cy - d / 2, d, d, "change", 1)
                else:
                    f.dot(cx, cy, 2.6 if small else 4.6, "fill")
                x0 += dx
            x0 += gap
    y = 379 if small else 342
    f.bar(x, y - 10, 10, 10, "change", 1)
    f.text(x + 17, y, "Changed", 14, 600)
    f.dot(x + 111, y - 5, 4.4, "fill")
    f.text(x + 124, y, "Unchanged", 14, 600)
    f.text(r, y, "One column per star", 13, 450, "muted", "end")
    changed = total["added"] + total["lost"]
    a, b = total["matches"]
    k = total["in_range"]
    first = f"{changed} observations moved in or out."
    if total["changed_match"] == 0:
        last = f"Both grids matched the same {a} of {k} periods."
    else:
        last = f"Period matches changed from {a} to {b} of {k}."
    if small:
        f.text(x, 420, first, 16, 700)
        f.text(x, 445, last, 15)
        f.text(x, 468, "Only the first peak counts.", 14, 450, "muted")
    else:
        f.text(x, 375, first + " " + last, 17, 650)
    return f.svg()
