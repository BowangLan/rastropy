"""Generate a full accounting of selected peaks and the affected exposures."""

import csv
from io import StringIO


def observations(rows):
    out = StringIO()
    fields = (
        "name",
        "position",
        "exposure",
        "hjd",
        "filter",
        "mag",
        "error",
        "before",
        "after",
        "added",
    )
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        for entry in r["delta"]:
            writer.writerow({"name": r["name"], **entry})
    return out.getvalue()


def table(rows, total):
    c = total["changes"]
    count = total["in_range"]
    first, second = total["matches"]
    a, b = total["post"]
    (mm, md), (dm, dd) = total["concordance"]
    lines = [
        "# Two representations of the same trial grid",
        "",
        "[What changed](README.md) · [Method](METHOD.md) · [Changed observations](changed.csv)",
        "",
        f"The {total['targets']} sources have "
        f"{total['epochs']:,} distinct source and exposure pairs.",
        f"The two searches shared {total['shared']:,} in-window observations.",
        f"{total['lost']} left a window and {total['added']} entered after rounding.",
        "The table below scores each star once, using the selected maximum.",
        "",
        "| Outcome | Changed | Compared |",
        "|---|---:|---:|",
        f"| Winning band | {c['band']} | 33 |",
        f"| First winning grid index | {c['index']} | 33 |",
        f"| First winning period in days | {c['period']} | 33 |",
        f"| Maximum power | {c['peak']} | 33 |",
        f"| Number of equal maxima | {c['multiplicity']} | 33 |",
        f"| Observation mask | {c['mask']} | 33 |",
        f"| Post-search decision | {c['post']} | 33 |",
        f"| Period match | {total['changed_match']} | {count} |",
        "",
        f"The original grid passed {a} candidates through the post-search cuts and",
        f"matched {first} periods. The rounded grid passed {b} and matched {second}.",
        "The post-search decision is evaluated for every star, including those",
        "that would fail the initial variability screen.",
        "",
        "| Band and index | Same mask | Changed mask |",
        "|---|---:|---:|",
        f"| Same | {mm} | {md} |",
        f"| Changed | {dm} | {dd} |",
        "",
        "## Each band considered independently",
        "",
        "A source contributes to both rows. The maximum displacement measures",
        "the largest frequency change in units of that star's nominal grid",
        "spacing. Repeated frequencies count adjacent pairs with identical",
        "binary32 storage within the same star and band.",
        "",
        "| Band | Trials | Repeats | Max shift | Power changed | Index changed | Mask changed |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in total["by_band"].items():
        lines.append(
            f"| {name.capitalize()} | {r['count']:,} | {r['same_frequency']} | "
            f"{r['max_steps']:.6f} | {r['peak']} | {r['index']} | {r['mask']} |"
        )
    lines.extend(
        [
            "",
            "## Every selected peak",
            "",
            "The first link opens the archived original search, the second the",
            "rounded search. Index shifts follow increasing frequency. **Out**",
            "and **In** compare observation IDs, even when the counts are equal.",
            "The error columns measure distance from the Keller Table 1 period in",
            "nominal frequency steps. The one-step rule uses the unrounded error.",
            "A dash marks systems outside the fixed set of 15 labels.",
            "",
            "| Source | Band | First index | Rounded index | Shift | Power "
            "changed | Out | In | Cuts¹ | Error | New error | Match¹ |",
            "|---|---|---:|---:|---:|---|---:|---:|---|---:|---:|---|",
        ]
    )

    def status(value):
        return "Yes" if value else "No"

    def flags(a, b, key):
        return status(a[key]) if a[key] == b[key] else status(a[key]) + " → " + status(b[key])

    for i, r in enumerate(rows):
        a, b = r["first"], r["second"]
        shift = f"{b['index'] - a['index']:+,}" if r["changed"]["index"] else "0"
        old, new, match = (
            (f"{a['error']:,.4f}", f"{b['error']:,.4f}", flags(a, b, "direct"))
            if r["compared"]
            else ("—",) * 3
        )
        band = a["band"] if not r["changed"]["band"] else a["band"] + " → " + b["band"]
        lines.append(
            f"| {r['name']} | {band} | [{a['index']:,}](../keller_sample/target{i:02}.json) "
            f"| [{b['index']:,}](cast{i:02}.json) | {shift} | {status(r['changed']['peak'])} "
            f"| {r['lost']} | {r['added']} | {flags(a, b, 'after')} | {old} | {new} | {match} |"
        )
    lines.extend(
        [
            "",
            "¹ A single answer applies to both grids. A change would be written",
            "as the original decision followed by the rounded decision.",
            "",
            "## Reading the exposure list",
            "",
            "The [CSV](changed.csv) uses the source name and ZTF exposure identifier",
            "as a key. `position` counts from zero within the frozen source.",
            "`hjd` is heliocentric Julian date. `mag` is the aligned magnitude,",
            "`error` the reported magnitude uncertainty. `before` and `after` are",
            "signed time offsets from the nearest fitted center, divided by the",
            "corresponding fitted duration. The transit test uses an open window",
            "from −0.5 to +0.5 duration, evaluated before the display division.",
            "`added` means the rounded grid includes the observation.",
            "",
        ]
    )
    return "\n".join(lines)
