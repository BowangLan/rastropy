"""Compare the two registered hosted runs without pooling repeated observations."""

import argparse
from collections import Counter
from html import escape

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development375.analysis import interval
from docs.benchmarks.development376.analysis import data
from docs.benchmarks.development376.charts import CCD, JWST, M13, NIGHT, SHORT
from docs.benchmarks.development376.tasks import HERE, TASKS
from docs.benchmarks.development376.verify import read

GROUPS = [("JWST", JWST), ("M13", M13), ("Palomar", CCD), ("Palomar · 24 frames", NIGHT)]


def compare(first, second):
    if not first["stable"] or not second["stable"]:
        return "Unavailable"
    if first["decision"] == second["decision"] == "Faster":
        return "Both faster"
    if first["decision"] == second["decision"] == "Slower":
        return "Both slower"
    return "No shared gain"


def score(row):
    return row["scores"]["stock-current"]


def label(r):
    return f"{r['paired'][0]:.2f}×" if r["stable"] else "—"


def interval_label(r):
    return interval(r["paired"]) if r["stable"] else "Withheld"


def graph(pairs, small):
    """All bars share one scale, 0–100% of the stock time saved."""
    w, pad, head, line, footer = (360, 12, 95, 51, 53) if small else (920, 24, 108, 37, 58)
    x, end = (12, 348) if small else (275, 675)
    left, right = (265, 348) if small else (793, 895)
    section = 32 if small else 38
    height = head + line * len(TASKS) + section * len(GROUPS) + footer
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{height}" '
        f'viewBox="0 0 {w} {height}" role="img" font-family="Arial, sans-serif">',
        "<title>Did the FITS speedups repeat on another hosted runner?</title>",
        "<desc>Paired Astropy time divided by Rastropy time. "
        "Bars show percent of time saved against Astropy on each machine.</desc>",
        "<style>text{fill:#142d42;font-variant-numeric:tabular-nums}.bg{fill:#fff}"
        ".first{fill:#117468}.next{fill:#7142a1}.quiet{fill:#475c70}.line{stroke:#dae4eb}"
        ".track{fill:#e8edf2}@media(prefers-color-scheme:dark){.bg{fill:#101d29}"
        "text{fill:#ecf2f7}.quiet{fill:#b0c2d4}.first{fill:#6ae0c3}.next{fill:#dbb4ff}"
        ".track{fill:#263a50}.line{stroke:#344b5e}}</style>",
        f'<rect class="bg" width="{w}" height="{height}" rx="13"/>',
    ]

    def text(x, y, s, size=14, style="", anchor="start", weight=500):
        out.append(
            f'<text class="{style}" font-size="{size}" x="{x}" y="{y}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>'
        )

    text(pad, 29 if small else 35, "Did the speedups repeat?", 22 if small else 27, weight=700)
    text(
        pad,
        52 if small else 62,
        "Rastropy vs. Astropy · two hosted runs"
        if small
        else "Rastropy vs. Astropy · Same files and code on two fresh hosted runners",
        14 if small else 17,
        "quiet",
    )
    y = head - 10
    text(
        pad,
        y,
        "Time saved · 0 to 100%" if small else "Image task",
        13 if small else 16,
        "quiet",
        weight=600,
    )
    if not small:
        text((x + end) // 2, y, "Time saved · 0 to 100%", 16, "quiet", "middle", 600)
    for stop, s, cls in ((left, "Original", "first"), (right, "Repeat", "next")):
        text(stop, y, s, 13 if small else 16, cls, "end", 700)
    y = head
    for name, tiers in GROUPS:
        out.append(f'<path class="line" d="M{pad} {y}H{w - pad}"/>')
        text(pad, y + 22 if small else y + 25, name, 14 if small else 17, weight=700)
        y += section
        for t in tiers:
            a, b = pairs[t]
            out.append(f'<g id="{t}"><title>{escape(SHORT[t])} · {label(a)} and {label(b)}</title>')
            text(pad, y + (14 if small else 23), SHORT[t], 13 if small else 16)
            for n, (r, stop, cls) in enumerate(((a, left, "first"), (b, right, "next"))):
                text(
                    stop, y + (14 if small else 23), label(r), 14 if small else 17, cls, "end", 700
                )
                bar = y + (22 if small else 8) + n * 11
                if r["stable"]:
                    fraction = 1 - 1 / r["paired"][0]
                    require(0 <= fraction < 1, "chart covers positive savings")
                    out.append(
                        f'<rect x="{x}" y="{bar}" width="{end - x}" height="8" '
                        'rx="2" class="track"/>'
                    )
                    out.append(
                        f'<rect x="{x}" y="{bar}" width="{(end - x) * fraction:.6f}" '
                        f'height="8" rx="2" class="{cls}">'
                        f"<title>{fraction:.1%} saved</title></rect>"
                    )
            out.append("</g>")
            y += line
    out.append(f'<path class="line" d="M{pad} {y}H{w - pad}"/>')
    text(
        pad,
        y + 21,
        "Longer bars save more time. 2× saves 50%."
        if small
        else "Top bar = original. Bottom bar = repeat. Longer bars save more time. 2× saves 50%.",
        12 if small else 15,
        "quiet",
    )
    text(
        pad,
        y + 40,
        "A dash means the repeat check failed."
        if small
        else "48 paired rounds per run. A dash means the within-run repeat check failed.",
        12 if small else 15,
        "quiet",
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def report(groups, pairs):
    machines = [read("m13", host)["host"]["model"] for host in ("primary", "repeat")]
    n = sum(compare(a, b) == "Both faster" for a, b in pairs.values())
    unavailable = sum(compare(a, b) == "Unavailable" for a, b in pairs.values())
    hundred = sum(a["hundred"] and b["hundred"] for a, b in pairs.values())
    alt = f"{n} of 16 tasks were faster on both hosted machines. {unavailable} unavailable."
    md = [
        f"""# Which unsigned FITS speedups repeated?

**{n} of 16 tasks** were faster with Rastropy on both hosted runs.
The joint result was unavailable for **{unavailable} of 16**.
**{hundred} of 16** cleared the 100× lower bound on both.

The [plan](REPLICATION.md) specified one fresh hosted measurement
using the same 44 exposures, code, 48-round schedule, controls and
output checks. We kept the [first run](REPORT.md) as the primary
result. The [repeat](REPEAT.md) stands on its own. The
[shared development machine](SECOND.md) is a third observation,
excluded from this two-run decision. No timings were pooled.

<picture>
  <source media="(max-width: 640px)" srcset="confirmation-mobile.svg">
  <img src="confirmation.svg" alt="{alt}">
</picture>

Compare the **share of Astropy time saved** on a common scale.
The upper bar is the original and the lower bar the repeat. A
speedup of 2× saves 50%, 5× saves 80% and 10× saves 90%.
Timing checks compare each method with a second worker on that
same run before comparing the two methods.

| Hosted run | Reported CPU | Faster | Slower | Inconclusive | Withheld |
|---|---|---:|---:|---:|---:|"""
    ]
    for (name, rows), model in zip(groups.items(), machines, strict=True):
        verdicts = Counter(score(r)["decision"] for r in rows.values() if score(r)["stable"])
        md.append(
            f"| {name} | {model} | {verdicts['Faster']} | {verdicts['Slower']} | "
            f"{verdicts['Inconclusive']} | {len(rows) - sum(verdicts.values())} |"
        )
    md.extend(
        [
            "",
            "## Paired speedup and 95% interval",
            "",
            "Each cell compares the same original `fits.getdata` calls to",
            "`rt.accelerate_fits_getdata(unsigned=True)` on that run.",
            "The intervals measure within-run sampling variation.",
            "A gain must qualify independently in each run.",
            "",
            "| Workload | Original | Repeat | Joint decision |",
            "|---|---:|---:|---|",
        ]
    )
    for t, (a, b) in pairs.items():
        title = groups["Original"][t]["title"]
        md.append(f"| {title} | {interval_label(a)} | {interval_label(b)} | {compare(a, b)} |")
    md.extend(
        [
            "",
            "Files, output digests, worker order and measured sources agree.",
            "The machines can share a CPU model. These repeated observations",
            "give no new [project votes](../../workflow-timings.md).",
            "",
        ]
    )
    return "\n".join(md)


def build():
    groups = {"Original": data(), "Repeat": data("repeat")}
    pairs = {t: (score(groups["Original"][t]), score(groups["Repeat"][t])) for t in TASKS}
    require(Counter(t for _, ts in GROUPS for t in ts) == Counter(tuple(TASKS)), "tasks")
    yield HERE / "CONFIRMATION.md", report(groups, pairs)
    for small in (True, False):
        yield HERE / ("confirmation" + ("-mobile" if small else "") + ".svg"), graph(pairs, small)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for path, content in build():
        if check:
            require(path.read_text() == content, f"stale {path}")
        else:
            path.write_text(content)
