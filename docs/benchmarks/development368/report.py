"""Render reproducible source counts separately from all speed measurements."""

import argparse
from collections import Counter
from html import escape
from urllib.parse import quote
from xml.etree import ElementTree

from docs.benchmarks.development368.collect import GROUPS, HERE, collection, pins, require
from docs.benchmarks.development368.survey import notebooks, plain, summary


def chart(rows, mobile):
    titles = {
        "io.fits.open": "fits.open",
        "table.Table.read": "Table.read",
        "io.fits.getdata": "fits.getdata",
        "table.Table": "Table",
        "io.fits.getheader": "fits.getheader",
        "coordinates.SkyCoord": "SkyCoord",
        "io.fits.getval": "fits.getval",
        "wcs.WCS": "WCS",
        "io.fits.info": "fits.info",
        "units.Quantity": "u.Quantity",
        "units.Unit": "u.Unit",
    }
    data = [
        (titles[k[8:]], row)
        for k, row in rows.items()
        if row["notebooks"] >= 25 or row["libraries"] >= 7
    ]
    width = 360 if mobile else 884
    step = 61 if mobile else 38
    top = 81 if mobile else 94
    height = top + step * len(data) + 33
    dest = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"'
        f' width="{width}" height="{height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Direct calls in public astronomy source code</title>',
        '<desc id="desc">Share with at least one direct call in each sample.'
        " Longer bars mean more sources. "
        + " ".join(
            f"{name} in {d['notebooks']} of 313 notebooks and {d['libraries']} of 10 libraries."
            for name, d in data
        )
        + "</desc>",
        "<style>text{font-family:system-ui,sans-serif;fill:#172b45;"
        "font-variant-numeric:tabular-nums}.dim{fill:#526680}.book{fill:#156b69}"
        ".lib{fill:#80499f}.track{fill:#e7edf4}</style>",
        '<rect width="100%" height="100%" rx="12" fill="#f9fbfe"/>',
    ]

    def label(x, y, text, size=13, weight=500, cls="", align="start"):
        dest.append(
            f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{align}"'
            f' font-weight="{weight}" font-size="{size}">{escape(text)}</text>'
        )

    def rect(x, y, w, cls):
        dest.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w:.3f}" height="10" rx="2"/>')

    left = 14 if mobile else 24
    label(left, 28 if mobile else 33, "Where do these calls appear?", 17 if mobile else 23, 720)
    label(
        left,
        48 if mobile else 56,
        "Share of sources containing each call",
        12 if mobile else 14,
        450,
        "dim",
    )
    samples = [
        (
            "notebooks",
            313,
            "Notebooks",
            "book",
            14 if mobile else 217,
            113 if mobile else 182,
            169 if mobile else 499,
        ),
        (
            "libraries",
            10,
            "Libraries",
            "lib",
            193 if mobile else 555,
            105 if mobile else 182,
            width - left,
        ),
    ]
    for field, total, word, cls, x, _, end in samples:
        label(x, 70 if mobile else 81, word, 12 if mobile else 14, 700, cls)
        label(end, 70 if mobile else 81, f"of {total}", 12 if mobile else 14, 550, "dim", "end")
    for i, (method, row) in enumerate(data):
        y = top + i * step
        dest.append(f'<g data-name="{method}">')
        dest.append(f'<path d="M{left} {y}H{width - left}" stroke="#dce4ef"/>')
        label(left, y + (20 if mobile else 24), method, 14, 620)
        cy = y + (38 if mobile else 19)
        for field, total, word, cls, x, w, end in samples:
            n = row[field]
            share = f"{n / total:.1%}" if 0 < n * 100 < total else f"{n / total:.0%}"
            rect(x, cy - 5, w, "track")
            if n:
                rect(x, cy - 5, w * n / total, cls)
            label(
                end,
                cy + 5,
                str(n) if mobile else f"{n}   ({share})",
                13 if mobile else 14,
                650,
                cls,
                "end",
            )
        dest.append("</g>")
    label(
        left,
        height - 13,
        "One count per source per call  ·  No timing data",
        11 if mobile else 13,
        500,
        "dim",
    )
    dest.append("</svg>")
    text = "\n".join(dest) + "\n"
    require(len(ElementTree.fromstring(text).findall("{*}g")) == len(data), "chart row count")
    return text


def report(rows, sources):
    revisions = pins()
    out = [
        "# Which Astropy calls appear in public notebooks?",
        "",
        "[Chart and interpretation](README.md) · [Collection revisions](revisions.txt)"
        " · [Notebook observations](notebooks.jsonl)",
        "",
        "Each notebook can count once for each name. **Calls** counts every direct site.",
        "**Plain** is the subset of notebooks needing no IPython filtering or skipped cells.",
        "The final column compares the separate ten-library study. All rows below refer to",
        "static occurrences. No code from the public notebooks was run.",
        "",
        "| Collection | Notebooks | Code cells | Plain | Imported Astropy | Direct call | Calls |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group in [*GROUPS, "All"]:
        cohort = [r for r in sources if group == "All" or collection(r["repo"]) == group]
        out.append(
            f"| {group} | {len(cohort)} | {sum(r['cells'] for r in cohort):,} | "
            f"{sum(map(plain, cohort))} | {sum(r['imports'] for r in cohort)} | "
            f"{sum(bool(r['calls']) for r in cohort)} |"
            f" {sum(sum(r['calls'].values()) for r in cohort):,} |"
        )
    status = Counter(v for r in sources for v in r["review"].values())
    out.extend(
        [
            "",
            f"The parser handled {status['filtered']} cells"
            f" after removing standalone IPython lines.",
            f"It set aside {status['magic']} whole-cell magics"
            f" and {status['unparsed']} cells with syntax it could not parse.",
            "",
            "## Direct call spellings",
            "",
            "Select a name to open the first matching notebook in repository and file order.",
            "The `astropy.` prefix is implicit. The collection count ranges from one to seven.",
            "",
            "| Call | Notebooks / 313 | Plain / 110 | Collections | Calls | Libraries / 10 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name, row in rows.items():
        if not row["notebooks"]:
            continue
        record = next(r for r in sources if name in r["calls"])
        repo = record["repo"]
        link = f"https://github.com/{repo}/blob/{revisions[repo][0]}/{quote(record['path'])}"
        out.append(
            f"| [`{name[8:]}`]({link}) | {row['notebooks']} | {row['plain']} | "
            f"{row['groups']} | {row['sites']} | {row['libraries']} |"
        )
    totals = [sum(collection(r["repo"]) == g for r in sources) for g in GROUPS]
    out.extend(
        [
            "",
            "## Notebook counts by collection",
            "",
            "Each column has its own sample size. A zero can indicate an indirect use",
            "that cannot be resolved by the scanner.",
            "",
            "| Call | "
            + " | ".join(f"{g} / {n}" for g, n in zip(GROUPS, totals, strict=True))
            + " |",
            "|---|" + "---:|" * len(GROUPS),
        ]
    )
    for name, row in rows.items():
        if row["notebooks"]:
            out.append(f"| `{name[8:]}` | " + " | ".join(map(str, row["by_group"])) + " |")
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = summary()
    for file, text in {
        "REPORT.md": report(results, notebooks()),
        "sources.svg": chart(results, False),
        "sources-mobile.svg": chart(results, True),
    }.items():
        path = HERE / file
        if args.check:
            require(path.read_text() == text, f"stale {file}")
        else:
            path.write_text(text)


if __name__ == "__main__":
    main()
