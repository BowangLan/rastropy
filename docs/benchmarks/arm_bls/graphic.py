"""Three time bars per host, sharing a zero and a scale across the figure."""

from docs.benchmarks.arm_bls import analysis as a
from docs.benchmarks.figures import Figure

COLOR = {"stock": "stock", "preview": "muted", "rust": "rust"}


def verdict(row):
    if row["decision"] == "Faster":
        return f"{row['ratio'][0]:.2f}× faster"
    if row["decision"] == "Slower":
        return f"{1 / row['ratio'][0]:.2f}× slower"
    return "Unstable repeats" if row["decision"] == "Withheld" else "Inconclusive"


def describe(data):
    lines = ["Median CPU seconds for 6,535,967 periods, one worker per search."]
    for label, record in data.items():
        row = record["clock"]["cpu"]
        times = ", ".join(f"{name} {row['median'][arm]:.2f} s" for arm, name in a.NAMES.items())
        lines.append(
            f"{a.PLATFORMS[label]}. {times}. NEON versus "
            f"Astropy. {verdict(row['pairs']['stock / rust'])}."
        )
    return " ".join(lines)


def chart(data, mobile=False):
    w, h, pad = (388, 564, 17) if mobile else (960, 458, 28)
    f = Figure(w, h, "One observed eclipse search on ARM64", describe(data))
    f.text(pad, 31, "ZTF   /   J1637+4917    ·    ARM64", 13, 720, "muted")
    f.text(
        pad,
        63,
        "Time to search 6.54 million periods"
        if mobile
        else "How long does one eclipse search take on ARM64?",
        18 if mobile else 27,
        760,
    )
    f.text(
        pad,
        89,
        "Median CPU time   ·   6 rounds   ·   1 worker"
        if mobile
        else "837 observations   ·   6,535,967 periods   ·   Median CPU time, 6 rounds, 1 worker",
        14 if mobile else 16,
        500,
        "muted",
    )
    largest = max(d["clock"]["cpu"]["median"][k] for d in data.values() for k in a.NAMES)
    for i, (key, platform) in enumerate(a.PLATFORMS.items()):
        y = 111 + i * (173 if mobile else 134)
        row = data[key]["clock"]["cpu"]
        decision = row["pairs"]["stock / rust"]
        f.line(pad, y, w - pad, y)
        f.text(pad, y + (28 if mobile else 38), platform, 17 if mobile else 19, 740)
        tone = "hit" if decision["decision"] == "Faster" else "muted"
        if mobile:
            f.text(w - pad, y + 28, verdict(decision), 14, 690, tone, "end")
        else:
            f.text(pad, y + 72, verdict(decision), 18, 710, tone)
            f.text(pad, y + 95, "NEON vs. Astropy", 14, 540, "muted")
        for j, (arm, name) in enumerate(a.NAMES.items()):
            cy = y + (58 + j * 36 if mobile else 30 + j * 36)
            left = pad if mobile else 237
            x = left + (119 if mobile else 148)
            span = w - pad - x - (76 if mobile else 97)
            time = row["median"][arm]
            f.text(left, cy + 5, name, 14 if mobile else 16, 630, COLOR[arm])
            f.bar(x, cy - 7, span, 14, "track", 3)
            f.bar(x, cy - 7, span * time / largest, 14, COLOR[arm], 3)
            f.text(w - pad, cy + 5, f"{time:.1f} s", 14 if mobile else 16, 690, "ink", "end")
        if mobile:
            f.text(pad, y + 160, "NEON build compared with Astropy", 13, 470, "muted")
    if mobile:
        f.line(pad, 466, w - pad, 466)
        for i, t in enumerate(
            (
                "All bars start at zero and use one scale.",
                "The preview predates the NEON filter.",
                "Both repeats must pass to show a ratio.",
            )
        ):
            f.text(pad, 493 + i * 23, t, 14, 480, "muted")
    else:
        f.line(pad, 380, w - pad, 380)
        f.text(
            pad,
            410,
            "All bars use one scale from zero. Every search found the same two tied peaks.",
            16,
            520,
        )
        f.text(
            pad,
            436,
            "The preview predates the NEON filter. A ratio "
            "requires stable repeats for both methods.",
            15,
            490,
            "muted",
        )
    return f.svg()
