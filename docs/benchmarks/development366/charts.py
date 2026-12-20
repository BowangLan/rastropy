"""Static paired charts and a self-contained catalog explorer."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development366.analysis import TITLES, for_chart, read, results
from docs.benchmarks.development366.study import HERE, TASKS, TRIALS, truth
from scripts.benchmark_charts import chart

FIGURES = {
    "matched": "SDSS · same 324,424 spectra",
    "overview": "SDSS · 1,158,118 spectra",
    "job": "SDSS · FITS to FITS",
    "calculate": "SDSS · three calculations",
    "lookback_time": "model.lookback_time",
    "comoving_distance": "model.comoving_distance",
    "absorption_distance": "model.absorption_distance",
}
OPERATIONS = {
    "job": ("FITS → FITS", "Read, calculate and save"),
    "calculate": ("Three calculations", "Time and both distances"),
    "lookback_time": ("lookback_time", "Elapsed cosmic time"),
    "comoving_distance": ("comoving_distance", "Line of sight"),
    "absorption_distance": ("absorption_distance", "Dimensionless path"),
}


def group(tier, record):
    case = TRIALS[tier]
    return dict(
        title=TITLES[tier],
        size=case.rows,
        field=case.field,
        distinct=truth(tier)["distinct"],
        options=case.options,
        clocks=results(record),
    )


def data():
    return {t: group(t, read(t)) for t in TASKS}


def entry(record, key, grouped):
    row = record["clocks"][key]
    result = for_chart(row)
    if grouped:
        result["previous"] = row["times"]["unique"]
    return result


def labels(groups, key):
    if key == "matched":
        for task in ("lookback_time", "job"):
            for tier in ("visual", "pipeline"):
                g = groups[tier]
                yield (
                    OPERATIONS[task][0] + " · " + g["field"],
                    f"{g['distinct']:,} distinct redshifts",
                    entry(g, task, False),
                )
    elif key == "overview":
        for op, (title, detail) in OPERATIONS.items():
            yield (title, detail, entry(groups["super"], op, False))
    else:
        for g in groups.values():
            yield (
                g["title"] + " · " + g["field"],
                f"{g['size']:,} spectra",
                entry(g, key, key in ("job", "calculate")),
            )


def build(groups):
    for key, title in FIGURES.items():
        rows = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=5000,
                show_saved=True,
                previous_label="Grouped" if key in ("job", "calculate") else None,
                microseconds=True,
            )
            root = ElementTree.fromstring(svg)
            if len(root.findall("{*}g")) != len(rows):
                raise ValueError("unexpected row count")
            yield HERE / (key + ("-mobile" if mobile else "") + ".svg"), svg
    html = HERE / "compare.html"
    payload = json.dumps(groups, allow_nan=False, indent=2, ensure_ascii=False).replace(
        "<", r"\u003c"
    )
    text, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        html.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("missing chart data")
    yield html, text


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            if path.read_text() != content:
                raise ValueError(f"stale {path}")
        else:
            path.write_text(content)
