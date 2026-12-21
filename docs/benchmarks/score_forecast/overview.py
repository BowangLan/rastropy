"""Matched means and timing limits for four predictions on the same later dates."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.score_forecast import analysis as a

SCORES = ("Likelihood", "Depth SNR")
WEIGHTS = ("Equal weights", "Reported errors")
COLORS = ("hit", "change")


def chart(summary, *, mobile=False):
    n = summary["stars"]
    methods = [summary["methods"][k] for k in a.KEYS]
    counts = [m["selected"]["all"] for m in methods]
    floors, passed = [sum(c[k] for c in counts) for k in ("possible", "supported")]
    n_predictions = sum(c["count"] for c in counts)
    require(n == 33 and all(c["eligible"] == n for c in counts), "all predictions")
    require(floors <= n_predictions == 132 and passed == 0, "registered outcome")
    w, h, pad = (427, 718, 19) if mobile else (973, 572, 30)
    title = "Did the predicted dips stand out?"
    desc = (
        "Average dimming contrast for the same 33 binaries. "
        + ", ".join(
            f"{name} {m['contrast']:.3f}" for name, m in zip(a.LABELS, methods, strict=True)
        )
        + f". {floors} of {n_predictions} windows could pass the phase test. {passed} passed."
    )
    f = Figure(w, h, title, desc)
    right = w - pad
    f.text(pad, 36 if mobile else 46, title, 21 if mobile else 29, 730)
    if mobile:
        f.text(pad, 63, "Mean dimming contrast across 33 binaries", 15, 490, "muted")
        f.text(pad, 86, "45,673 ZTF measurements in 2020–25", 15, 490, "muted")
    else:
        f.text(pad, 76, "Mean dimming contrast across 33 binaries", 18, 490, "muted")
        f.text(right, 76, "45,673 ZTF measurements in 2020–25", 18, 550, "muted", "end")
    start = pad + 97 if mobile else pad + 164
    end = right - 65 if mobile else right - 100
    for i, weight in enumerate(WEIGHTS):
        y = 131 + i * 145 if mobile else 122 + i * 134
        f.text(pad, y, weight, 17 if mobile else 20, 690)
        for j, score in enumerate(SCORES):
            s = methods[2 * i + j]
            c = s["contrast"]
            require(0 <= c <= 1, "positive group average")
            row = y + (37 if mobile else 38) + j * (37 if mobile else 39)
            f.text(pad, row, score, 14 if mobile else 18, 630, COLORS[j])
            for length, style in [(1, "track"), (c, COLORS[j])]:
                f.bar(
                    start,
                    row - (13 if mobile else 16),
                    (end - start) * length,
                    16 if mobile else 19,
                    style,
                    4,
                )
            f.text(right, row, f"{c:.3f}", 16 if mobile else 19, 720, "ink", "end")
    y = 398 if mobile else 368
    f.text(
        pad,
        y,
        "Zero means no net dimming. At 1, every point"
        if mobile
        else "Zero means no net dimming. At 1, all points inside the predicted dip "
        "are fainter than all points outside.",
        14 if mobile else 16,
        480,
        "muted",
    )
    if mobile:
        f.text(pad, y + 22, "inside the dip is fainter than every point outside.", 14, 480, "muted")
    top = 449 if mobile else 396
    f.line(pad, top, right, top)
    f.text(pad, top + 39, "Could the phase test pass?", 18 if mobile else 21, 700)
    y = top + 60
    width = (right - pad) / n_predictions
    f.bar(pad, y, width * (n_predictions - floors) - 2, 22, "fill", 4)
    f.bar(right - width * floors + 2, y, width * floors - 2, 22, "stock", 4)
    if mobile:
        for i, (n, label, style) in enumerate(
            (
                (n_predictions - floors, "ruled out by the observing dates", "muted"),
                (floors, "could pass on these dates", "stock"),
                (passed, "actually passed", "ink"),
            )
        ):
            baseline = y + 58 + i * 32
            f.text(pad + 40, baseline, n, 18, 730, style, "end")
            f.text(pad + 52, baseline, label, 15, 600, style)
        f.text(pad, h - 44, "Four forecasts per binary share the same dates.", 14, 490, "muted")
        f.text(pad, h - 21, "Cutoff for all 132 forecasts is 1 in 2,640.", 14, 490, "muted")
    else:
        f.text(
            pad,
            y + 55,
            f"{n_predictions - floors} ruled out by the observing dates",
            18,
            670,
            "muted",
        )
        f.text(right, y + 55, f"{floors} could pass  ·  {passed} passed", 18, 690, "stock", "end")
        f.text(
            pad,
            h - 23,
            "Four forecasts per binary share the same dates. "
            "The cutoff for all 132 forecasts is 1 in 2,640.",
            16,
            490,
            "muted",
        )
    return f.svg()
