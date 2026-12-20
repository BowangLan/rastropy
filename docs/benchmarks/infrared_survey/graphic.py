"""Compact time and recovery comparisons with a common scale in each chart."""

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.figures import Figure
from docs.benchmarks.infrared_survey.signals import BINS


def millis(t):
    return f"{t * 1000:.2f} ms" if t < 0.01 else f"{t * 1000:.0f} ms"


def timings(speed, results, *, mobile=False):
    w, h, x = (410, 562, 18) if mobile else (980, 455, 30)
    r = w - x
    a = speed["stats"]["direct"]
    whole, fit = a["wall"], a["fit_wall"]
    require(all(d["decision"] == "Faster" for d in (whole, fit)), "speed claims")
    limit = whole["median"]["stock"]
    outcome = results["observed"]
    title = "Finding flares in two infrared bands"
    alt = (
        f"From local FITS to CSV, Astropy took {millis(limit)}. "
        f"Rastropy took {millis(whole['median']['rust'])}. "
        f"The fits took {millis(fit['median']['stock'])} and {millis(fit['median']['rust'])}. "
        f"The same {outcome['matched']} of {outcome['n']} hosts matched a catalog peak date."
    )
    f = Figure(w, h, title, alt)
    f.text(
        x,
        30 if mobile else 35,
        "WISE   /   823 PUBLISHED FLARE HOSTS",
        13 if mobile else 15,
        720,
        "muted",
    )
    if mobile:
        f.text(x, 62, "Finding flares in two", 24, 740)
        f.text(x, 94, "infrared bands", 24, 740)
        f.text(x, 119, "Median elapsed time on one CPU", 15, 500, "muted")
    else:
        f.text(x, 75, title, 31, 740)
        f.text(r, 73, "Median time · 1 CPU", 17, 500, "muted", "end")
    for i, (name, s) in enumerate(
        zip(("FITS to candidate CSV", "Bayesian Blocks fits only"), (whole, fit), strict=True)
    ):
        y = (158 + 162 * i) if mobile else (125 + 136 * i)
        if not mobile:
            name += "  ·  " + ("317,755 exposures" if i == 0 else "1,610 light curves")
        f.text(x, y, name, 16 if mobile else 20, 710)
        f.text(r, y, f"{s['ratio'][0]:.2f}× faster", 16 if mobile else 22, 740, "rust", "end")
        start = x + (87 if mobile else 122)
        end = r - (79 if mobile else 107)
        for j, (arm, alias) in enumerate((("stock", "Astropy"), ("rust", "Rastropy"))):
            yy = y + (37 if mobile else 36) + (44 if mobile else 38) * j
            value = s["median"][arm]
            width = (end - start) * value / limit
            require(0 < value <= limit, "elapsed range")
            f.text(x, yy, alias, 15 if mobile else 18, 640, arm)
            f.bar(start, yy - 15, end - start, 18, "track", radius=2)
            f.bar(start, yy - 15, width, 18, arm, radius=min(width / 2, 2))
            f.text(r, yy, millis(value), 15 if mobile else 18, 650, "ink", "end")
        f.line(x, y + (114 if mobile else 102), r, y + (114 if mobile else 102))
    if mobile:
        f.text(x, 473, "Both found 238 candidates.", 17, 740)
        f.text(x, 499, "225 matched a catalog date within 90 days.", 15)
        f.text(x, 536, "36 paired rounds  ·  Same scale for all bars", 14, 500, "muted")
    else:
        f.text(
            x, 403, "Both found 238 candidates. 225 matched a catalog date within 90 days.", 19, 660
        )
        f.text(
            x,
            431,
            "36 matched rounds on one CPU. All bars start at zero and use the same time scale.",
            16,
            500,
            "muted",
        )
    return f.svg()


def recovery(m, *, mobile=False):
    w, h, x = (410, 553, 18) if mobile else (980, 442, 30)
    r = w - x
    title = "How often did the search locate the peak?"
    alt = (
        "Within 90 days of the catalog, 16 of 234 hosts matched with 2–8 visits, "
        "29 of 174 with 9–15, and 180 of 397 with at least 16. "
        "18 could not be fit. All 823 remain in the total."
    )
    f = Figure(w, h, title, alt)
    if mobile:
        f.text(x, 37, "How often did the search", 23, 730)
        f.text(x, 66, "locate the peak?", 23, 730)
        f.text(x, 97, "Count a match within 90 days of the catalog.", 15)
    else:
        f.text(x, 49, title, 29, 730)
        f.text(
            x,
            83,
            "A match falls within 90 days of the catalog date. Group hosts by usable visits.",
            18,
        )
    yy = 128 if mobile else 118
    for k, name, color in [(0, "Observed", "hit"), (1, "Shuffled mean", "change")]:
        sx = x + (142 if mobile else 174) * k
        f.bar(sx, yy - 10, 20, 9, color)
        f.text(sx + 28, yy, name, 15 if mobile else 17, 610, color)
    start = x if mobile else x + 167
    end = r if mobile else r - 213
    axis = 164 if mobile else 157
    row = 66 if mobile else 47
    for tick in (0, 10, 20, 30, 40, 50):
        pos = start + tick / 50 * (end - start)
        anchor = "middle"
        if tick == 0:
            anchor = "start"
        elif tick == 50:
            anchor = "end"
        f.text(pos, axis, f"{tick}%", 13 if mobile else 15, 520, "muted", anchor)
        if not mobile:
            f.line(pos, axis + 10, pos, axis + row * 4 + 7)
    if not mobile:
        f.text(x, axis, "Visits", 15, 650, "muted")
        f.text(r, axis, "Date matches", 15, 650, "muted", "end")
    for i, k in enumerate(BINS):
        value = m["strata"][k]
        count = value["matched"]
        n = value["n"]
        observed = count / n
        shuffled = value["shuffled"]["matched"] / n
        require(0 <= observed <= 0.5 and 0 <= shuffled <= 0.5, "range")
        y = axis + row * i + (34 if mobile else 37)
        text = f"{count} of {n}  ·  {observed:.1%}" if i else f"{n} too short"
        f.text(x, y, k + " visits" if mobile else k, 15 if mobile else 18, 680)
        f.text(r, y, text, 15 if mobile else 17, 630, "ink", "end")
        top = y + (9 if mobile else -16)
        f.bar(start, top, end - start, 11, "track")
        if i:
            f.bar(start, top, 2 * (end - start) * observed, 11, "hit")
            f.bar(start, top + 14, 2 * (end - start) * shuffled, 5, "change", radius=1)
    if mobile:
        f.line(x, 431, r, 431)
        f.text(x, 462, "225 matches in the observed data.", 17, 710)
        f.text(x, 490, "The median across 100 shuffles was 10.", 15)
        f.text(x, 524, "These hosts were selected for known flares.", 14, 500, "muted")
    else:
        f.line(x, 359, r, 359)
        f.text(
            x,
            393,
            "225 observed matches. Shuffling the same visits 100 times gave a median of 10.",
            18,
            670,
        )
        f.text(
            x,
            421,
            "All hosts have known flares. Visit counts alone cannot explain these differences.",
            16,
            500,
            "muted",
        )
    return f.svg()
