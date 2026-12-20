"""Render the public survey comparisons from the measured clocks and label counts."""

import argparse
import json
from html import escape
from xml.etree import ElementTree as XML

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.variability.verify import (
    ARMS,
    CLOCKS,
    HERE,
    JOBS,
    LENGTHS,
    PROJECT,
    RUN,
    analyze,
    read,
    wilson,
)
from examples.sparse_survey import AMPLITUDES

SIGNALS = ("Flash", "Plateau", "Dip")
LABELS = ("One-visit flash", "Three-visit plateau", "Two-visit dip")


def seconds(value):
    if value < 1:
        return f"{value * 1e3:.2f} ms"
    return f"{value:,.2f} s"


def percent(n, d, digits=1):
    v = round(n / d * 100, digits)
    if v == 100 and n < d:
        return f">{100 - 10**-digits:.{digits}f}%"
    if v == 0 and n:
        return f"<{10**-digits:.{digits}f}%"
    return f"{v:.{digits}f}%"


def interval(values, digits=2):
    v, lo, hi = values
    return f"{v:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def comparisons():
    data = {}
    for tier in reversed(JOBS):
        doc = read(tier)
        data[tier] = {}
        for n in (None, *LENGTHS):
            result = analyze(doc, n)
            c = result["counts"]
            result["ci"] = {
                k: [wilson(a, b) for a, b in zip(c[k], c["n"], strict=True)]
                for k in ("split", "flag", "hit")
            }
            data[tier][str(n or "all")] = result
    return data


def svg(r, small=False):
    """A common zero baseline for durations and a second for detection fractions."""
    w, h, pad = (360, 422, 14) if small else (948, 475, 28)
    a, b = [r["seconds"][arm]["wall"] for arm in ("stock", "rust")]
    clock = r["clocks"]["wall"]
    factor = f"{clock['ratio'][0]:.2f}×" if clock["decision"] != "Withheld" else "—"
    c = r["counts"]
    title = f"Screening {r['size']:,} simulated light curves"
    quiet = f"{c['flag'][0]:,} of {c['n'][0]:,} quiet curves flagged"
    desc = f"Astropy {seconds(a)}. Rastropy {seconds(b)}. Paired speedup {factor}. {quiet}. "
    desc += "Recovery at amplitudes 2, 3, 4, 6 and 10 times the median visit error. "
    for j, label in enumerate(LABELS):
        desc += (
            label
            + " "
            + ", ".join(percent(c["hit"][k], c["n"][k]) for k in range(5 * j + 1, 5 * j + 6))
            + ". "
        )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        'role="img" font-family="Arial, sans-serif">',
        f"<title>{title}</title><desc>{escape(desc)}</desc>",
        """<style>
text{fill:#112b43;font-variant-numeric:tabular-nums}
.paper{fill:#f6f9fc}.track{fill:#dfe8f1}.muted{fill:#425d76}.line{stroke:#c8d6e5}
.stock{fill:#315b96}.rust{fill:#ac1846}.hit{fill:#007460}
@media(prefers-color-scheme:dark){
text{fill:#f2f8fe}.paper{fill:#101d2b}.track{fill:#31465e}.muted{fill:#b5cbe1}.line{stroke:#3d5770}
.stock{fill:#97c2ff}.rust{fill:#ff99b7}.hit{fill:#72e0c5}}
</style>""",
        f'<rect class="paper" width="{w}" height="{h}" rx="15"/>',
    ]

    def text(x, y, label, f=16, css="", bold=False, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{f}" class="{css}" '
            f'font-weight="{700 if bold else 500}" text-anchor="{anchor}">{escape(label)}</text>'
        )

    def bar(x, y, width, height, cls):
        parts.append(f'<rect x="{x}" y="{y}" width="{width:.7f}" height="{height}" class="{cls}"/>')

    def rule(y):
        parts.append(f'<path d="M{pad} {y}H{w - pad}" class="line"/>')

    if small:
        text(pad, 30, f"{r['size']:,} simulated light curves", 20, bold=True)
        text(pad, 53, "8–22 visits  ·  total fitting and detection time", 13, "muted")
    else:
        text(pad, 42, title, 28, bold=True)
        text(
            pad,
            72,
            "8–22 visits per source   ·   fit and flag every "
            "curve on one CPU   ·   shorter bars are faster",
            17,
            "muted",
        )
    x, span, right = (86, 170, 346) if small else (148, 473, 742)
    for i, (key, label, value) in enumerate([("stock", "Astropy", a), ("rust", "Rastropy", b)]):
        y = 82 + 27 * i if small else 113 + 34 * i
        text(pad, y, label, 14 if small else 20, key, True)
        bar(x, y - (10 if small else 13), span, 10 if small else 14, "track")
        bar(x, y - (10 if small else 13), span * value / max(a, b), 10 if small else 14, key)
        text(right, y, seconds(value), 14 if small else 19, bold=True, anchor="end")
    if small:
        text(pad, 141, f"{factor} paired speedup", 15, "hit", True)
        text(w - pad, 141, "Identical results", 13, "muted", False, "end")
        rule(157)
    else:
        text(843, 122, factor, 31, "hit", True, "middle")
        text(843, 147, "paired speedup", 16, "muted", False, "middle")
        rule(174)
    text(
        pad,
        184 if small else 210,
        "What fraction of signals did both recover?",
        15 if small else 22,
        bold=True,
    )
    text(
        pad,
        206 if small else 236,
        "Signal strength in units of the median visit error",
        13 if small else 16,
        "muted",
    )
    start = 76 if small else 232
    step = (w - pad - start) / 5
    for j, amp in enumerate(AMPLITUDES):
        x = start + (j + 0.5) * step
        text(x, 232 if small else 266, str(amp) + "×", 14 if small else 17, "muted", True, "middle")
    for i, label in enumerate(SIGNALS if small else LABELS):
        y = 256 + 40 * i if small else 297 + 48 * i
        text(pad, y + 4, label, 13 if small else 17, bold=True)
        for j in range(5):
            k = 1 + 5 * i + j
            x = start + (j + 0.5) * step
            n, d = c["hit"][k], c["n"][k]
            pct = percent(n, d)
            text(
                x, y, pct, (11 if len(pct) > 5 else 12) if small else 18, bold=True, anchor="middle"
            )
            span = step - (10 if small else 24)
            bar(round(x - span / 2, 3), y + 6, span, 5 if small else 7, "track")
            bar(round(x - span / 2, 3), y + 6, span * n / d, 5 if small else 7, "hit")
    rule(361 if small else 426)
    pct = percent(c["flag"][0], c["n"][0], 2)
    text(pad, 385 if small else 455, f"{quiet} ({pct})", 14 if small else 17, "hit", True)
    if small:
        text(pad, 408, "Flash, plateau and dip last 1, 3 and 2 visits.", 13, "muted")
    else:
        text(w - pad, 455, "Every boundary and detection matched", 16, "muted", False, "end")
    parts.append("</svg>")
    result = "\n".join(parts) + "\n"
    XML.fromstring(result)
    return result


def report(data):
    out = [
        "# Timings, stability and detection counts",
        "",
        "[Interpretation](README.md) · [Method](METHOD.md) · [Verifier](verify.py) · "
        "[Input generator and detector](../../../examples/sparse_survey.py)",
        "",
        "**Screening** means fitting and finding candidate events. **Fit** excludes "
        "the detector. Durations below are totals over scored visits, in seconds, "
        "with warm-ups excluded. The paired columns use the median across rounds "
        "and 95% intervals from resampling whole rounds. The speedup is the ratio "
        "of paired clocks measured in the same round. A withheld row reports "
        "the observed numbers for inspection without a speed claim.",
        "",
        "Each sample has a separate machine and input batch size. Use the largest "
        "sample for the primary result. Each draw has five lengths in a fixed "
        "order. A length slice is exploratory. Results cannot be added across tiers.",
    ]
    clocks = dict(
        zip(CLOCKS, ("Screening wall", "Screening CPU", "Fit wall", "Fit CPU"), strict=True)
    )
    for t, group in data.items():
        a = group["all"]
        d = read(t)
        link = f"{PROJECT}/actions/runs/{RUN}/job/{JOBS[t]}"
        out.extend(
            [
                "",
                f"## {a['size']:,} simulated light curves",
                "",
                f"[{a['rounds']} paired rounds]({t}.json) · "
                f"[Hosted run]({link}) · {d['host']['model']}",
                "",
                f"The two Rust processes each ran {a['size']:,} scored fits with zero "
                f"fallbacks. Each implementation returned {a['counts']['edges']:,} "
                "boundary values including endpoints. All arrays, detections, flags and hits "
                "matched in the warm-up and scored draws.",
                "",
                "| Timed stage | Astropy | Repeat | Rastropy | Repeat "
                "| Paired ratio | Seconds saved per round | Decision |",
                "|---|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for k, label in clocks.items():
            times = " | ".join(f"{a['seconds'][arm][k]:.6f}" for arm in ARMS)
            score = a["clocks"][k]
            out.append(
                f"| {label} | {times} | {interval(score['ratio'])} | "
                f"{interval(score['saving'], 4)} | {score['decision']} |"
            )
        mib = " · ".join(
            f"{label} {a['mib'][arm]:.2f}"
            for label, arm in zip(("Astropy", "repeat", "Rastropy", "repeat"), ARMS, strict=True)
        )
        out.extend(
            [
                "",
                f"Process peaks in MiB including imports, setup and checks. {mib}.",
                "",
                "### Speed by number of visits and repeat agreement",
                "",
                "Each repeat column divides the first process time by its independent "
                "repeat within each round. Both 95% intervals must lie within 0.95–1.05. "
                "Only a qualified lower limit of at least 100 earns the last mark.",
                "",
                "| Visits | Stage | Astropy (s) | Rastropy (s) | Paired "
                "ratio | Astropy repeat | Rastropy repeat | Decision | ≥100× |",
                "|---|---|---:|---:|---:|---:|---:|---|---|",
            ]
        )
        for n, r in group.items():
            for k, label in clocks.items():
                s = r["clocks"][k]
                times = " | ".join(f"{r['seconds'][arm][k]:.6f}" for arm in ("stock", "rust"))
                ratios = " | ".join(
                    interval(x, 4) for x in [s["ratio"], s["checks"]["stock"], s["checks"]["rust"]]
                )
                out.append(
                    f"| {n} | {label} | {times} | {ratios} | "
                    f"{s['decision']} | {'yes' if s['hundred'] else 'no'} |"
                )
        out.extend(
            [
                "",
                "### Scientific outcomes",
                "",
                "Split means more than one block. Flag means at least one proper "
                "block cleared the cut. A recovery also requires the correct sign and "
                "at least 50% intersection over union in visit indices. The percentage "
                "uses recoveries for injected signals and flags for quiet curves. "
                "Intervals are 95% Wilson intervals conditional on the simulation. "
                "Signal amplitudes use the median visit uncertainty in that window.",
                "",
                "| Visits | Shape | Amplitude | Objects | "
                "Split | Flag | Recovered | Rate (%) [95%] |",
                "|---|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for n, r in group.items():
            c = r["counts"]
            for i, num in enumerate(c["n"]):
                label = SIGNALS[(i - 1) // 5] if i else "Quiet"
                amp = AMPLITUDES[(i - 1) % 5] if i else "—"
                pct = interval([v * 100 for v in r["ci"]["hit" if i else "flag"][i]], 3)
                out.append(
                    f"| {n} | {label} | {amp} | {num} | {c['split'][i]} | "
                    f"{c['flag'][i]} | {c['hit'][i] if i else '—'} | {pct} |"
                )
    return "\n".join(out) + "\n"


def html(data):
    template = (HERE / "explorer.html").read_text()
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    require("<" not in payload and template.count("@@DATA@@") == 1, "embedded comparison")
    return template.replace("@@DATA@@", payload)


def files():
    data = comparisons()
    primary = data["super"]["all"]
    return {
        "REPORT.md": report(data),
        "screening.svg": svg(primary),
        "screening-mobile.svg": svg(primary, True),
        "compare.html": html(data),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for name, content in files().items():
        path = HERE / name
        if check:
            require(path.read_bytes() == content.encode(), f"stale file {name}")
        else:
            path.write_text(content)
        print(name)
