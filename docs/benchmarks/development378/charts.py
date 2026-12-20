"""Rank by notebook prevalence. Always show the scalar slowdown and the list control."""

import argparse
from urllib.parse import quote

from docs.benchmarks.development378.analysis import data
from docs.benchmarks.development378.snippets import examples, scopes
from docs.benchmarks.development378.tasks import CASES, HERE, PRIMARY, TASKS
from docs.benchmarks.development378.verify import REVISION
from scripts.method_comparison import PROJECT, generate, pair, portable, view
from scripts.paired_bars import elapsed

INFO = {
    "open": (
        "15 JWST files · science and error",
        "Open each file once and keep two arrays. Rust locates the images. Astropy "
        "maps the pixels, so some work is deferred until access.",
    ),
    "read": (
        "SDSS · 546,856 rows and 23 fields",
        "Read the whole table. Rust checks packed fields for completeness. Astropy "
        "builds the columns and issues the same warnings.",
    ),
    "getdata": (
        "5 M13 images · 7.24 million pixels",
        "Rust checks the FITS offset and converts the signed storage to native "
        "unsigned pixels. The returned arrays are independent and writable.",
    ),
    "table": (
        "SDSS · 546,856 fresh FITS records",
        "Start with freshly loaded records for each version. Rust gathers independent "
        "columns and decodes the fixed-width names. File I/O is outside this timer.",
    ),
    "header": (
        "15 JWST science headers",
        "Rust checks the first image extension and scans card positions. Astropy "
        "returns new, editable headers. No pixel values are read.",
    ),
    "sky": (
        "SDSS · 546,856 positions in degrees",
        "Pass two float64 degree quantities. Rust checks that each pair is already in "
        "range. The result is an ordinary Astropy ICRS coordinate.",
    ),
    "getval": (
        "15 JWST files · one key per file",
        "Rust scans each primary header and extracts a simple string. The scope "
        "reopens every file. No cross-call header cache is enabled.",
    ),
    "wcs": (
        "TESS · 20 prepared headers",
        "Use fresh headers in each version. Rust prepares the header and SIP "
        "distortion arrays. Astropy and WCSLIB build the projection. File reading is "
        "excluded.",
    ),
    "info": (
        "15 JWST summaries · in memory",
        "Rust extracts the extension summaries. Astropy formats them and writes to a "
        "StringIO stream. This excludes terminal rendering.",
    ),
    "scalar": (
        "SDSS · 4,096 separate numbers",
        "Each float produces a scalar. Astropy handles every value, and the scope "
        "adds dispatch overhead. For this loop, leave the scope off.",
    ),
    "unit": (
        "102 strings · 14 ValueErrors",
        "Use the default registry. Rust parses 60 expressions and helps suggest "
        "corrections in 14 failure cases. The original errors and their text are "
        "retained.",
    ),
    "collect": (
        "SDSS · 4,096 existing quantities",
        "An additional case. Rust collects the list into one array. The two Rastropy "
        "workers disagreed beyond the allowed range. Creating the list is excluded.",
    ),
}
FITS = ("open", "getdata", "header", "getval", "info")
CATALOG = ("read", "table", "sky", "wcs")
UNITS = ("scalar", "unit", "collect")
VIEWS = [
    view(
        "common",
        "11 common calls",
        "call",
        PRIMARY,
        "The same calls inside and outside the indicated scopes. Ranked by the number "
        "of public notebooks using each name.",
    ),
    view(
        "fits",
        "FITS images",
        "call",
        FITS,
        "One scope per batch. Mapped reads can delay pixel access. Unsigned M13 reads "
        "include decoding every pixel.",
    ),
    view(
        "catalog",
        "Tables and sky",
        "call",
        CATALOG,
        "Table.read includes file access. The other three calls start with prepared "
        "inputs. Open a row for the exact code.",
    ),
    view(
        "units",
        "Units",
        "call",
        UNITS,
        "Scalar construction delegates. The extra list example returns one array and "
        "is excluded from the count of 11.",
    ),
]
CHARTS = {
    "overview": ("Astropy vs. Rastropy", "11 common calls · same data and CPU", PRIMARY),
    "images": ("FITS image calls", "15 JWST exposures or five M13 frames", FITS),
    "sky": ("Tables and coordinates", "SDSS catalog and TESS exposures", CATALOG),
    "units": ("Which calls use Rust?", "Two forms of Quantity and unit parsing", UNITS),
}


def notebook(info):
    link = info["example"]
    return (
        "https://github.com/"
        + link["repo"]
        + "/blob/"
        + info["revision"]
        + "/"
        + quote(link["path"])
    )


def chart(rows, keys):
    return [
        dict(
            id=k,
            label=rows[k]["usage"]["expr"],
            detail=INFO[k][0],
            scopes=scopes(k),
            times=rows[k]["times"],
            score=rows[k]["score"],
        )
        for k in keys
    ]


def interactive(items):
    rows = {}
    for key in TASKS:
        r = items[key]
        usage = r["usage"]
        source = f"{PROJECT}/blob/{REVISION}/examples/common_calls.py#L{usage['line']}"
        scopes_text = ", ".join("rt." + name for name in scopes(key))
        rows[key] = dict(
            key=key,
            call=usage["expr"],
            context=INFO[key][0],
            rounds=r["rounds"],
            explain=INFO[key][1],
            source=source,
            scopes={"main": scopes_text},
            examples=dict(call=examples(key)),
            clocks=dict(
                call=dict(
                    times=r["times"], checks=r["checks"], scores={"stock-current": r["score"]}
                )
            ),
        )
    return portable(
        378,
        "How fast are common Astropy calls?",
        "Notebook count",
        dict(stock="Astropy", current="Rastropy"),
        [pair("main", "Original vs. scoped", "stock", "current")],
        VIEWS,
        rows,
    )


def survey(items):
    lines = [
        """# Where do these calls appear?

[Selection method](METHOD.md) · [All argument counts](forms.json) ·
[Scanner](forms.py) · [Recompute](usage.py) · [Guide](README.md)

Names qualify by appearing in at least 25 notebooks or seven library
releases. Each linked notebook contains a call with the chosen number
of positional arguments and keyword names. Values and data types can
differ from the benchmark. “Sites” counts appearances in source code.

| API | Notebooks | Libraries | Sites in notebooks | Package sites | Form | Matches | Example |
|---|---:|---:|---:|---:|---|---:|---|"""
    ]
    for key in PRIMARY:
        q = items[key]["usage"]
        example = q["example"]
        label = example["repo"].split("/")[0]
        lines.append(
            f"| `{CASES[key].api}` | {q['notebooks']} | {q['libraries']} | "
            f"{q['sites']} | {q['library_sites']} | {q['form']} | {q['hits']} | "
            f"[{label}]({notebook(q)}) |"
        )
    lines.extend(
        [
            "",
            """Across 214 notebooks with recognized calls, 184 contain a selected
name and 88 use only the selected names. Matching argument forms
narrows those counts to 147 and 29. Among 2,031 notebook sites,
1,421 have a selected name and 890 also match the measured form.
In ten packages, the names account for 1,140 of 2,848 sites.

The sample includes one single-argument `Unit` site in notebooks.
Seven libraries use this name. Our 102 unit strings come from
[public packages](../development299/METHOD.md). We have no
population estimate for scalar versus list quantities, masked
tables, in-memory headers or any other input type.

[Notebook revisions](../development368/revisions.txt) ·
[Survey limitations](../development368/README.md) ·
[Packages and source files](../development229/SURVEY.md)
""",
        ]
    )
    return "\n".join(lines)


def entries():
    items = data()
    for name, (title, subtitle, keys) in CHARTS.items():
        for small in (False, True):
            path = HERE / (name + ("-mobile" if small else "") + ".svg")
            yield path, elapsed(chart(items, keys), title, subtitle, small)
    yield HERE / "compare.html", interactive(items)
    yield HERE / "SOURCES.md", survey(items)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    generate(entries(), parser.parse_args().check)
