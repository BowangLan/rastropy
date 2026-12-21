"""Two independently fitted periods for the same observed star. No magnitude clipping."""

import math

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_objective import analysis, fold, study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure


def chart(stars, mobile=False):
    (row,) = (r for r in stars if r["name"] == "J1513+7037")
    t, x, _ = study.prepare(row["index"], "known")[0][:3]
    model = BoxLeastSquares(t, x)
    y = np.median(x) - x
    lo = math.floor(float(y.min()))
    hi = math.ceil(float(y.max()))
    n = len(t)
    require(n == row["n"] == 434 and (lo, hi) == (-4, 3), "illustration")
    w, h, pad = (398, 830, 18) if mobile else (968, 519, 28)
    title = "Two fits to the same 434 observations"
    alt = (
        "ZTF J1513+7037. Likelihood selects a box covering 76% of the orbit and includes "
        "346 observations. Depth SNR selects ten in a box 5.7% of a cycle wide, recovering "
        "the published period. Both fits give every measurement equal weight."
    )
    f = Figure(w, h, title, alt)
    f.text(pad, 29, "ZTF   /   J1513+7037    ·    EQUAL WEIGHTS", 13, 700, "muted")
    f.text(pad, 62, "Two fits to 434 observations" if mobile else title, 21 if mobile else 27, 760)
    f.text(pad, 88, f"Published period   {row['period']:.8f} days", 15 if mobile else 17, 520)
    f.line(pad, 106, w - pad, 106)
    for j, (k, label, tone) in enumerate(
        zip(analysis.SCORES, analysis.LABELS, ("hit", "change"), strict=True)
    ):
        fit = row[k]
        phase, mask = fold.phase(model, t, fit)
        x0 = pad if mobile else pad + 476 * j
        width = (w - 2 * pad) if mobile else 435
        top = 137 + (305 * j if mobile else 0)
        bottom = top + (205 if mobile else 215)
        verdict = "Match" if fit["direct"] else "Miss"
        f.text(x0, top, label, 18 if mobile else 21, 740, tone)
        f.text(x0 + width, top, verdict, 16 if mobile else 18, 700, tone, "end")
        period = fit["days"]
        f.text(x0, top + 26, f"Fitted period   {period:.9f} days", 15, 550)
        px = x0 + 43
        span = width - 58
        ytop = top + 46

        def sx(phase, px=px, span=span):
            return px + span * (0.5 + phase)

        def sy(mag, ytop=ytop, bottom=bottom):
            return ytop + (bottom - ytop) * (mag - lo) / (hi - lo)

        width_phase = fit["duration"] / period
        f.items.append('<g opacity="0.12">')
        f.bar(sx(-0.5 * width_phase), ytop, span * width_phase, bottom - ytop, tone, 0)
        f.items.append("</g>")
        for mag in (lo, -2, 0, 2):
            f.line(px, sy(mag), px + span, sy(mag))
            f.text(px - 10, sy(mag) + 5, str(mag).replace("-", "−"), 14, 500, "muted", "end")
        for inside in (False, True):
            f.items.append('<g opacity="0.9">' if inside else '<g opacity="0.53">')
            for offset, delta in zip(phase[mask == inside], y[mask == inside], strict=True):
                f.dot(sx(offset), sy(delta), 2.6 if inside else 1.8, tone if inside else "muted")
            f.items.append("</g>")
        for p, lbl in ((-0.5, "−0.5"), (0, "Phase 0"), (0.5, "+0.5")):
            f.text(sx(p), bottom + 20, lbl, 13, 480, "muted", "middle")
        f.text(
            x0,
            bottom + 49,
            f"{int(mask.sum())} inside   ·   {width_phase:.1%} of a cycle",
            16,
            670,
            tone,
        )
        if mobile and j == 0:
            f.line(pad, 408, w - pad, 408)
    f.line(pad, h - 91, w - pad, h - 91)
    if mobile:
        notes = (
            "Both charts show magnitude relative to",
            "the median. Dimmer points are lower.",
            "Color marks the predicted eclipse.",
        )
    else:
        notes = (
            "Both charts show magnitude relative to the median. Dimmer points appear lower.",
            "The shaded interval is the fitted duration. Colored points fall inside the eclipse.",
        )
    for j, note in enumerate(notes):
        f.text(pad, h - 64 + j * (23 if mobile else 29), note, 14 if mobile else 16, 490, "muted")
    return f.svg()
