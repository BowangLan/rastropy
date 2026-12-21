"""Compare the two runtimes within each row, with a linear scale starting at zero."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure

CASES = {
    "eclipse_budget": ("64 Gaia candidates", "ZTF · BoxLeastSquares"),
    "bls_screen": ("33 known binaries", "ZTF · BoxLeastSquares"),
    "infrared_survey": ("823 infrared flare hosts", "WISE · Bayesian Blocks"),
    "sparse_dispatch": ("2M simulated light curves", "Bayesian Blocks"),
    "gaussian_pruning": ("GJ 1243 flare search", "Kepler · Bayesian Blocks"),
}


def duration(seconds):
    if seconds < 1:
        return f"{seconds * 1000:.0f} ms"
    if seconds >= 60:
        return f"{seconds / 60:.2f} min"
    return f"{seconds:.2f} s"


def labels(studies):
    require(list(studies) == list(CASES), "five measured examples")
    for key, item in studies.items():
        clock = item["clock"]
        d = item[clock]
        subject, task = CASES[key]
        yield (
            subject,
            task + (" · CPU" if clock == "cpu" else " · elapsed"),
            duration(d["astropy"]),
            duration(d["rastropy"]),
            f"{d['ratio'][0]:.2f}×",
            d["rastropy"] / d["astropy"],
        )


def summary(studies):
    return " ".join(
        f"{title}, {detail}. Astropy {a}, Rastropy {r}, {speed} faster."
        for title, detail, a, r, speed, _ in labels(studies)
    )


def plot(studies, small=False):
    w, top, height, pad = (398, 91, 103, 17) if small else (1000, 87, 77, 26)
    bottom = top + height * len(CASES)
    f = Figure(w, bottom + 12, "Astropy vs. Rastropy on the same inputs", summary(studies))
    right = w - pad
    if small:
        f.text(pad, 30, "Time for each job", 21, 750)
        f.text(pad, 54, "Compare bars within a row. Shorter is faster.", 14, 500, "muted")
    else:
        f.text(pad, 36, "Time for each job", 26, 750)
        f.text(pad, 65, "Compare bars within a row. Shorter is faster.", 17, 450, "muted")
        f.text(right, 61, "Speedup", 17, 650, "muted", "end")
    for j, (name, style) in enumerate((("Astropy", "stock"), ("Rastropy", "rust"))):
        x = (pad + 117 * j) if small else (528 + 155 * j)
        y = 78 if small else 48
        f.bar(x, y - 10, 22, 9, style)
        f.text(x + 29, y, name, 15 if small else 18, 700, style)
    for i, (title, detail, ref, fast, speed, fraction) in enumerate(labels(studies)):
        y = top + i * height
        f.line(pad, y, right, y)
        f.text(pad, y + (25 if small else 34), title, 17 if small else 21, 700)
        f.text(pad, y + (46 if small else 57), detail, 13 if small else 16, 500, "muted")
        f.text(right, y + (25 if small else 46), speed, 18 if small else 24, 750, "rust", "end")
        left = pad if small else 361
        length = 243 if small else 337
        value_x = right if small else 845
        for j, (label, scale, style) in enumerate(((ref, 1, "stock"), (fast, fraction, "rust"))):
            mid = y + (65 + 21 * j if small else 27 + 23 * j)
            bar = 10 if small else 13
            width = scale * length
            # No minimum visible width. The shortest is about one pixel on mobile.
            f.bar(left, mid - bar / 2, width, bar, style, radius=min(2, width / 5))
            f.text(
                value_x, mid + (5 if small else 6), label, 15 if small else 18, 650, style, "end"
            )
    return f.svg()
