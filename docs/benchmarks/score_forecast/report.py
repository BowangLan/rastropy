"""Report the four prespecified comparisons with an explicit overlap diagnostic."""

from collections import Counter
from fractions import Fraction

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.score_forecast import analysis as a
from docs.benchmarks.score_forecast import graphic, overview

NAMES = {
    k: f"{overview.SCORES[i % 2]} · {overview.WEIGHTS[i // 2].lower()}"
    for i, k in enumerate(a.KEYS)
}
CHANGES = (
    "Likelihood → SNR, equal weights",
    "Likelihood → SNR, reported errors",
    "Equal → errors, likelihood",
    "Equal → errors, SNR",
)
CUTS = dict(all="None", initial="Initial", post="Post-search", both="Both")


def overlap(rows):
    """Count identical solutions without shrinking the original family of tests."""
    windows, masks, possible = set(), set(), Counter()
    positives = []
    for s in rows:
        fits = list(s["fits"].values())
        possible[sum(v["limit"]["possible"] for v in fits)] += 1
        for v in fits:
            window = (s["name"], v["days"], v["duration"], v["center"])
            p = v["phase"]
            require(p["eligible"] and p["n"] == s["update"] + s["final"], "later coverage")
            windows.add(window)
            masks.add((s["name"], p["mask"]))
            if p["tail"] is not None:
                positives.append((Fraction(*map(int, p["fraction"])), s["name"]))
    value, star = min(positives)
    return dict(
        solutions=len(windows),
        masks=len(masks),
        positions=[possible[i] for i in range(len(a.KEYS) + 1)],
        smallest=dict(name=star, fraction=a.fraction(value), value=float(value)),
    )


def lines(rows, summary):
    methods = summary["methods"]
    yield "# How well did each search predict later dimming?"
    yield ""
    yield (
        "[Overview](README.md) · [Study plan](METHOD.md) · [132 predictions](full.csv) · "
        "[132 paired changes](changes.csv) · [Numerical summary](summary.json)"
    )
    yield ""
    yield (
        "We used **45,673 later ZTF detections** to test the period, duration "
        "and center returned by each earlier search. All four forecasts for a "
        "star used the same later dates and magnitudes. We fixed the eclipse "
        "windows before checking later brightness. We did not refit them here."
    )
    yield ""
    yield "## Which predicted windows contained fainter observations?"
    yield ""
    yield (
        "The contrast is the fraction of inside–outside pairs with a fainter point inside, "
        "minus the fraction with a brighter point inside. A tie contributes zero. "
        "Each binary counts once in the mean. The error choice applies to the original "
        "fit only. A larger positive contrast means stronger separation by brightness."
    )
    yield ""
    yield "| Discovery setting | Mean contrast | Positive | Zero or negative | Phase passes |"
    yield "|---|---:|---:|---:|---:|"
    for k, label in NAMES.items():
        m = methods[k]
        non = m["reasons"].get("direction", 0)
        require(m["selected"]["all"]["eligible"] == 33, "coverage")
        yield (f"| {label} | {m['contrast']:.6f} | {33 - non} | {non} | {len(m['passes'])} |")
    yield ""
    yield (
        "The main comparison changes the objective while keeping equal weights. "
        "The other rows are secondary. Compare the two predictions for each "
        "star using the exact pair counts before displaying rounded changes."
    )
    yield ""
    yield (
        "| Comparison | Mean change | Higher | Lower | Same | Changed fits | "
        "Discovery masks changed | Later masks changed |"
    )
    yield "|---|---:|---:|---:|---:|---:|---:|---:|"
    for label, c in zip(CHANGES, summary["changes"], strict=True):
        yield (
            f"| {label} | {graphic.sign(c['delta'], 6)} | {c['higher']} | {c['lower']} | "
            f"{c['same']} | {c['changed_peak']} | {c['changed_discovery']} | "
            f"{c['changed_later']} |"
        )
    yield ""
    yield (
        "A changed fit has a different period, duration or center. "
        "Two different fits can select the same observations at one set of dates "
        "and different observations years later."
    )
    yield ""
    yield "## What happened to J1513+7037?"
    yield ""
    (star,) = [r for r in rows if r["name"] == "J1513+7037"]
    yield (
        f"The initial variability screen would have excluded this system. "
        f"All four predictions use {star['update'] + star['final']:,} later observations. "
        "A match means the first peak fell within one original frequency step."
    )
    yield ""
    yield (
        "| Discovery setting | Period (days) | Match | Inside | Contrast | "
        "Best possible phase fraction | Observed fraction |"
    )
    yield "|---|---:|---|---:|---:|---:|---:|"
    for k, label in NAMES.items():
        f = star["fits"][k]
        p = f["phase"]
        tail = "No dimming" if p["tail"] is None else f"{p['tail']:.6f}"
        yield (
            f"| {label} | {f['days']:.9f} | {'Yes' if f['direct'] else 'No'} | "
            f"{p['inside']:,} | {graphic.sign(p['contrast'])} | "
            f"{f['limit']['floor']:.6f} | {tail} |"
        )
    yield ""
    yield (
        "Only the equal-weight SNR solution matched. Its predicted dip selected "
        "fainter observations. Even perfect dimming in that window would miss the "
        "phase threshold on the dates we have. For the two weighted solutions the "
        "timing allowed a pass, but the observations showed no net dimming."
    )
    yield ""
    yield from a.phase_coverage.explanation(
        {
            NAMES[k]: dict(limits=methods[k]["limits"], supported=len(methods[k]["passes"]))
            for k in a.KEYS
        }
    )
    o = summary["overlap"]
    x = o["smallest"]
    yield ""
    yield (
        "Rotate the window through one complete cycle. The phase fraction is "
        "the share of the cycle with an equally strong or stronger positive "
        "[standardized rank statistic](../eclipse_selection/phases.py). "
        "A pass needs a positive contrast, five points on each side and a fraction "
        f"at most **1/{a.DIVISOR:,}** ({1 / a.DIVISOR:.7f}). The smallest measured "
        f"fraction was {x['value']:.7f} for {x['name']}."
    )
    yield ""
    yield (
        "A count of 132 predictions describes **33 stars**. In an additional check we "
        f"found {o['solutions']} distinct fitted windows and {o['masks']} distinct later "
        "masks, counting each star separately. The cutoff still uses all 132. "
        f"For {o['positions'][0]} stars the dates alone ruled out a pass for all four "
        f"settings. For {o['positions'][4]} stars every setting could in principle pass."
    )
    yield ""
    yield "## Would the discovery cuts change the conclusion?"
    yield ""
    yield (
        "Each entry counts forecasts after the indicated cuts. Eligible means at least "
        "five later points on each side of the window. All 132 original predictions "
        "remain in the primary result."
    )
    yield ""
    yield "| Discovery setting | Cuts | Retained | Eligible | Pass possible | Passed |"
    yield "|---|---|---:|---:|---:|---:|"
    for k, label in NAMES.items():
        for group, title in CUTS.items():
            c = methods[k]["selected"][group]
            yield (
                f"| {label} | {title} | {c['count']} | {c['eligible']} | "
                f"{c['possible']} | {c['supported']} |"
            )
    yield ""
    yield "## All 33 systems"
    yield ""
    yield (
        "Contrasts use all later observations. The last column counts how many "
        "of the four settings could have passed given the dates alone."
    )
    yield ""
    yield (
        "| Source | Later detections | Likelihood | SNR | Weighted likelihood | "
        "Weighted SNR | Could pass |"
    )
    yield "|---|---:|---:|---:|---:|---:|---:|"
    for s in rows:
        fits = [s["fits"][k] for k in a.KEYS]
        cells = " | ".join(graphic.sign(v["phase"]["contrast"]) for v in fits)
        count = sum(f["limit"]["possible"] for f in fits)
        yield f"| {s['name']} | {s['update'] + s['final']:,} | {cells} | {count} |"
    yield ""
    yield (
        "These are [known variables](../keller_sample/README.md). "
        "The later observations were used in other exploratory analyses. "
        "A uniform shift in phase is a model. Nonuniform cadence, calibration "
        "changes, detection limits, aliases, correlated noise or a changing "
        "ephemeris can affect this comparison. A missed threshold does not rule "
        "out an eclipse. The original frequency test and these later checks answer "
        "different questions."
    )


def report(rows, summary):
    return ("\n".join(lines(rows, summary)) + "\n").encode()
